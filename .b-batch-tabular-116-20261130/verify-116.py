#!/usr/bin/env python3
"""Independent source <-> payload <-> database verification for the 116 batch.

Runs on host 32 (needs docker exec for psql and direct access to the snapshot).
None of the three paths trusts the builder:

  A. source  : re-read the source file from the read-only snapshot and rebuild the
               row digest from the SOURCE bytes with an independent CSV parse
  B. payload : sha256 of the payload file against the contract
  C. database: read every row back out of the loaded instance and digest it in SQL

A and C sharing a digest is the point: the builder sits outside the comparison.
This is the check that caught the UTF-16 record-counting bug in an earlier box, so
it stays even though the builder already asserts rows == records - header.

NULL handling: every column in this batch is text with null_policy
empty_string=preserve_not_null, so the payload carries no NULLs and the database
carries no NULLs. SQL uses chr(24) as a coalesce sentinel only so the concat is
well defined; if it ever fired, the digest would differ and the check would fail
rather than silently pass.
"""
import csv
import hashlib
import io
import json
import os
import subprocess
import sys
import zipfile

SNAP = "/opt/mydocker/xiangrugu/data/imports/usedata/2026-10-07-bootstrap"
PKG = "/opt/mydocker/xiangrugu/data/var/b-batch/tabular-116-20261130/pkg"


def resolve(chain):
    segs = chain.split("!")
    blob = open(os.path.join(SNAP, segs[0]), "rb").read()
    if len(segs) == 1:
        return blob
    target = "/".join(segs[1:])

    def find(zf, path):
        if path in zf.namelist():
            return zf.read(path)
        parts = path.split("/")
        for i in range(len(parts), 0, -1):
            pre = "/".join(parts[:i])
            if pre in zf.namelist():
                data = zf.read(pre)
                rest = "/".join(parts[i:])
                try:
                    inner = zipfile.ZipFile(io.BytesIO(data))
                except zipfile.BadZipFile:
                    if rest:
                        continue
                    return data
                return find(inner, rest) if rest else data
        raise KeyError("member not found: %r" % path)

    return find(zipfile.ZipFile(io.BytesIO(blob)), target)


def make_psql(container):
    pw = subprocess.run(
        ["docker", "inspect", "--format",
         "{{range .Config.Env}}{{println .}}{{end}}", container],
        capture_output=True, text=True).stdout
    secret = next(l.split("=", 1)[1] for l in pw.splitlines()
                  if l.startswith("POSTGRES_PASSWORD="))

    def psql(sql):
        p = subprocess.run(
            ["docker", "exec", "-e", "PGPASSWORD", container,
             "psql", "-h", "127.0.0.1", "-U", "postgres", "-d", "xiangrugu",
             "-X", "-q", "-t", "-A", "-v", "ON_ERROR_STOP=1", "-c", sql],
            capture_output=True, text=True,
            env={**os.environ, "PGPASSWORD": secret})
        if p.returncode != 0:
            raise RuntimeError("psql failed: %s" % p.stderr[-300:])
        return p.stdout.strip()

    return psql


def main():
    art = sys.argv[1] if len(sys.argv) > 1 else "/work/artifacts"
    container = sys.argv[2] if len(sys.argv) > 2 else "xrg-iso-tab116-pg"
    contract = json.load(open(os.path.join(art, "contract-tabular-116.json")))["objects"]
    psql = make_psql(container)
    print("contract tables: %d   container: %s" % (len(contract), container))

    ok = bad = 0
    rows_total = 0
    failures = []
    for name in sorted(contract):
        e = contract[name]

        # --- A: digest derived from the SOURCE, independent of the builder ---
        raw = resolve(e["source_chain"])
        body = raw[3:] if raw[:3] == b"\xef\xbb\xbf" else raw
        # decode with the encoding the contract recorded, not an assumption: 87 of the
        # 114 are gb18030 and would fail a utf-8 decode
        text = body.decode(e["encoding"])
        if text.startswith("\ufeff"):
            text = text[1:]
        lines = [l for l in text.split("\n") if l.strip()]
        src_rows = [r for r in csv.reader(io.StringIO("\n".join(lines[1:]), newline=""),
                                          delimiter=",", quotechar='"', doublequote=True)
                    if r]
        src_h = hashlib.sha256(
            "\x1e".join("\x1f".join(r) for r in src_rows).encode("utf-8")).hexdigest()

        # --- B: payload digest against the contract ---
        blob = open(os.path.join(art, "%s.payload.tsv" % name), "rb").read()
        pay_ok = hashlib.sha256(blob).hexdigest() == e["payload_sha256"]

        # --- C: digest computed inside the database from the stored rows ---
        parts = ", ".join('coalesce("%s",chr(24))' % c["target_column"]
                          for c in e["columns"])
        sql = ("SELECT encode(sha256(convert_to(string_agg(concat_ws(chr(31), %s), "
               "chr(30) ORDER BY ctid),'UTF8')),'hex'), count(*) FROM \"%s\".\"%s\""
               % (parts, e["target_schema"], e["target_table"]))
        out = psql(sql).split("|")
        db_h = out[0] if out and out[0] else None
        db_n = int(out[1]) if len(out) > 1 else -1

        good = pay_ok and db_n == e["row_count"] == len(src_rows) and db_h == src_h
        if good:
            ok += 1
        else:
            bad += 1
            failures.append({"table": name, "rows_contract": e["row_count"],
                             "rows_source": len(src_rows), "rows_db": db_n,
                             "payload_ok": pay_ok,
                             "src_sha": src_h[:16], "db_sha": (db_h or "")[:16]})
        rows_total += db_n

    print("VERIFIED_OK=%d  MISMATCH=%d  ROWS_DB=%d" % (ok, bad, rows_total))
    if failures:
        print("MISMATCHES (first 10 of %d):" % len(failures))
        for f in failures[:10]:
            print(" ", json.dumps(f, ensure_ascii=False))
    return 0 if bad == 0 else 5


if __name__ == "__main__":
    sys.exit(main())