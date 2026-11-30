#!/usr/bin/env python3
"""Load the 11-object tabular batch and read it back exactly.

Targets are the AUTHORITATIVE names from naming-draft.json; columns are the
AUTHORITATIVE fields from object-mapping.json. Nothing here invents a name.

Five checks, deliberately separated because they answer different questions:

  source -> payload   independent of the parser. Re-reads the carrier bytes, counts
                      records on its own path, and re-splits the payload to compare
                      field-for-field. The previous box had no such step: payload_bytes
                      and row_count were both derived from its own parse, so a lost first
                      line was invisible. (This is a builder-side gap; the four-item
                      readback only ever verifies payload <-> database, and is not at
                      fault.)
  struct              table name, schema, column names/order/types vs the authority
  count               count(*) exact, never reltuples
  values              full readback equals the payload cell for cell, with SQL NULL
                      as None and '' as '' -- JSON keeps them distinct, psql --csv does
                      not, which is why the transport is json_agg(to_jsonb(x)) -> base64
  payload             payload sha256 equals the contract
"""
import base64
import csv
import hashlib
import io
import json
import os
import pathlib
import sys
import zipfile

sys.path.insert(0, "/work")
import psycopg  # noqa: E402

WORK = pathlib.Path("/work")
ART = WORK / "artifacts"
SNAP = pathlib.Path("/snap/2026-10-07-bootstrap")
SCHEMA = "harv"
LOCK_TIMEOUT_MS = 5000
STATEMENT_TIMEOUT_MS = 60000
IDLE_IN_TXN_TIMEOUT_MS = 60000


def fail(msg):
    print("FAIL: %s" % msg)
    raise SystemExit(2)


def qrel(name, schema=SCHEMA):
    return '"%s"."%s"' % (schema, name)


def resolve(chain):
    segs = chain.split("!")
    blob = (SNAP / segs[0]).read_bytes()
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


def decode(body, name):
    if body[:3] == b"\xef\xbb\xbf":
        return body[3:].decode("utf-8"), "utf-8"
    if body[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return body[2:].decode("utf-16"), "utf-16"
    if name == "tib19pdb_orig.txt":
        return body.decode("cp1251"), "cp1251"
    for enc in ("utf-8", "gb18030", "cp1251"):
        try:
            return body.decode(enc), enc
        except UnicodeDecodeError:
            continue
    raise SystemExit("undecodable: %s" % name)


def unescape(field):
    """Inverse of esc(): walk the string so \\\\ becomes \\ before \\t/\\n/\\r."""
    out = []
    i = 0
    while i < len(field):
        ch = field[i]
        if ch == "\\" and i + 1 < len(field):
            nxt = field[i + 1]
            out.append({"\\": "\\", "t": "\t", "n": "\n", "r": "\r"}.get(nxt, nxt))
            i += 2
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def source_fields(e):
    """Independent source re-parse: bytes -> text -> rows, no payload involved."""
    name = e["source_chain"].split("!")[-1].split("/")[-1]
    raw = resolve(e["source_chain"])
    sha = hashlib.sha256(raw).hexdigest()
    if sha != e["source_sha256"]:
        fail("source_sha256[%s]: %s != %s" % (name, sha, e["source_sha256"]))
    text, enc = decode(raw, name)
    if enc != e["encoding"]:
        fail("encoding[%s]: %s != %s" % (name, enc, e["encoding"]))
    records = text.count("\n")
    if not text.endswith("\n"):
        records += 1
    phys = text.split("\n")
    if phys and phys[-1] == "":
        phys = phys[:-1]
    nonempty = [l for l in phys if l.strip()]
    rows = [r for r in csv.reader(io.StringIO("\n".join(nonempty), newline=""),
                                  delimiter=e["delimiter"], quotechar='"',
                                  doublequote=True) if r]
    n_header = 0 if e["headerless_first_line_is_data"] else 1
    body = rows[n_header:]
    if records - n_header != len(body):
        fail("source[{0}]: {1} records - {2} header != {3} rows".format(
            name, records, n_header, len(body)))
    return body, records


def payload_fields(pf, ncol):
    """Re-split the payload the way COPY will, so the comparison is against bytes."""
    text = pf.read_bytes().decode("utf-8")
    out = []
    for line in text.split("\n"):
        if line == "":
            continue
        fields = line.split("\t")
        if len(fields) != ncol:
            fail("payload ragged: %d fields != %d" % (len(fields), ncol))
        out.append([unescape(f) for f in fields])
    return out


def ddl_for(e):
    parts = []
    for c in e["columns"]:
        parts.append('"%s" %s' % (c["target_column"], c["pg_type"]))
    return "CREATE TABLE %s (%s)" % (qrel(e["target_table"], e["target_schema"]),
                                     ", ".join(parts))


def readback(cur, e):
    """json_agg(to_jsonb(row)) -> in-DB base64 -> strip psql wrap -> json.loads.

    to_jsonb takes the whole row as ONE argument, so there is no MAX_FUNCTION_ARGS
    limit (json_build_array and jsonb_build_array both cap at 100; one source has 159
    columns). It also keeps native types, and NULL stays JSON null while '' stays "".
    """
    cols = e["columns"]
    sql = ("SELECT encode(convert_to(j::text, 'UTF8'), 'base64') FROM ("
           "SELECT json_agg(to_jsonb(x)) AS j FROM %s x) t"
           % qrel(e["target_table"], e["target_schema"]))
    cur.execute(sql)
    row = cur.fetchone()
    raw = row[0] if row else None
    if raw is None:
        return []
    stream = "".join(ln.strip() for ln in raw.split("\n"))
    if len(stream) >= 2 and stream.startswith('"') and stream.endswith('"'):
        stream = stream[1:-1]
    elif '"' in stream:
        fail("readback_transport[%s]: unexpected quote" % e["target_table"])
    if stream.strip() in ("", "null"):
        return []
    objs = json.loads(base64.b64decode(stream).decode("utf-8"))
    names = [c["target_column"] for c in cols]
    out = []
    for o in objs:
        if len(o) != len(names):
            fail("readback_column_count[%s]: %d != %d"
                 % (e["target_table"], len(o), len(names)))
        out.append([o[n] for n in names])
    return out


def main():
    contract = json.loads((ART / "contract-tabular-11.json").read_bytes())["objects"]
    con = psycopg.connect(host=os.environ.get("PGHOST", "127.0.0.1"),
                          port=int(os.environ.get("PGPORT", "5437")),
                          dbname=os.environ.get("PGDATABASE", "xiangrugu_iso"),
                          user="postgres",
                          password=open("/secrets/iso.pw").read().strip(),
                          autocommit=True)
    results = []
    problems = []
    with con.cursor() as cur:
        cur.execute("BEGIN")
        try:
            for what, ms in (("lock_timeout", LOCK_TIMEOUT_MS),
                             ("statement_timeout", STATEMENT_TIMEOUT_MS),
                             ("idle_in_transaction_session_timeout", IDLE_IN_TXN_TIMEOUT_MS)):
                cur.execute("SET LOCAL %s = %d" % (what, ms))
            for what in ("lock_timeout", "statement_timeout",
                         "idle_in_transaction_session_timeout"):
                cur.execute("SELECT current_setting(%s)", (what,))
                print("SETLOCAL in-txn %-38s = %s" % (what, cur.fetchone()[0]))
            cur.execute("CREATE SCHEMA IF NOT EXISTS %s" % SCHEMA)

            for tb in sorted(contract):
                e = contract[tb]
                pf = ART / ("%s.payload.tsv" % tb)
                pbytes = pf.read_bytes()
                psha = hashlib.sha256(pbytes).hexdigest()
                if psha != e["payload_sha256"]:
                    fail("payload_sha256[%s]: %s != %s" % (tb, psha, e["payload_sha256"]))
                cur.execute(ddl_for(e))
                if pbytes:
                    with cur.copy("COPY %s (%s) FROM STDIN" % (
                            qrel(e["target_table"], e["target_schema"]),
                            ", ".join('"%s"' % c["target_column"] for c in e["columns"]))) as cp:
                        cp.write(pbytes.decode("utf-8"))
                results.append((tb, e, pf, pbytes))
            cur.execute("COMMIT")
        except BaseException:
            cur.execute("ROLLBACK")
            raise
        for what in ("lock_timeout", "statement_timeout"):
            cur.execute("SELECT current_setting(%s)", (what,))
            print("SETLOCAL post-commit %-30s = %s" % (what, cur.fetchone()[0]))

        for tb, e, pf, pbytes in results:
            sch = e["target_schema"]
            # (0) source -> payload, independent of the builder's parse
            src_body, src_records = source_fields(e)
            pay = payload_fields(pf, len(e["columns"]))
            src_ok = (pay == src_body)
            first_src_diff = None
            if not src_ok:
                if len(pay) != len(src_body):
                    first_src_diff = "payload %d rows vs source %d" % (len(pay), len(src_body))
                else:
                    for i, (a, b) in enumerate(zip(pay, src_body)):
                        if a != b:
                            for j, (x, y) in enumerate(zip(a, b)):
                                if x != y:
                                    first_src_diff = "row %d col %d (%s): payload=%r source=%r" % (
                                        i, j, e["columns"][j]["target_column"], x, y)
                                    break
                            break
            # (a) structure
            cur.execute(
                "SELECT column_name, data_type FROM information_schema.columns "
                "WHERE table_schema=%s AND table_name=%s ORDER BY ordinal_position",
                (sch, tb))
            got_cols = cur.fetchall()
            want = [(c["target_column"], c["pg_type"]) for c in e["columns"]]
            struct_ok = got_cols == want
            # (b) exact count
            cur.execute("SELECT count(*) FROM %s" % qrel(tb, sch))
            n = cur.fetchone()[0]
            count_ok = (n == e["row_count"])
            # (c) values
            got = readback(cur, e)
            vals_ok = (got == src_body)
            first_val_diff = None
            if not vals_ok:
                if len(got) != len(src_body):
                    first_val_diff = "readback %d vs source %d" % (len(got), len(src_body))
                else:
                    for i, (a, b) in enumerate(zip(got, src_body)):
                        if a != b:
                            for j, (x, y) in enumerate(zip(a, b)):
                                if x != y:
                                    first_val_diff = "row %d col %d (%s): db=%r src=%r" % (
                                        i, j, e["columns"][j]["target_column"], x, y)
                                    break
                            break
            # (d) payload digest
            pay_ok = hashlib.sha256(pbytes).hexdigest() == e["payload_sha256"]
            ok = src_ok and struct_ok and count_ok and vals_ok and pay_ok
            print("%-54s %-5s %-6s %-6s %-7d %-7s %-7s %s" % (
                tb[:54], sch, "OK" if ok else "FAIL", struct_ok, n, vals_ok, pay_ok,
                "" if ok else "FIRST: src=%s val=%s" % (first_src_diff, first_val_diff)))
            if not ok:
                problems.append({"table": tb, "source_to_payload_ok": src_ok,
                                 "struct_ok": struct_ok, "count_ok": count_ok, "count": n,
                                 "values_ok": vals_ok, "payload_ok": pay_ok,
                                 "first_source_difference": first_src_diff,
                                 "first_value_difference": first_val_diff})
        cur.execute("SELECT count(*) FROM information_schema.tables "
                    "WHERE table_schema='harv' AND table_type='BASE TABLE'")
        print("\nTABLES_IN_HARV = %d" % cur.fetchone()[0])
        cur.execute("SELECT sum(c) FROM (SELECT 1 AS c LIMIT 0) q")
    con.close()
    (WORK / "verify-report.json").write_text(
        json.dumps({"tables": len(contract), "problems": problems},
                   ensure_ascii=False, indent=1))
    print("TABLES=%d  PROBLEMS=%d" % (len(contract), len(problems)))
    return 0 if not problems else 3


if __name__ == "__main__":
    sys.exit(main())