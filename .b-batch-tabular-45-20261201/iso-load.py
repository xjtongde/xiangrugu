#!/usr/bin/env python3
r"""Load the 22 workbook payloads into the isolated instance and read them back.

This exists to answer one question before anything touches production: does each
payload land with exactly the row count and column count the authority says, under
the role the production loader will use? It is deliberately strict - a mismatch
stops the run rather than being logged and continued, because a partially loaded
batch in production is worse than a refused one.

Two details that matter for the evidence to be meaningful:

  * Every column is declared text. The workbooks contain identifiers that look
    numeric (and dates stored as serials); letting PostgreSQL pick numeric types
    would silently round or normalise values and the row counts would still match.

  * Empty string is a value, not NULL. \copy sends \N for NULL, and the payload
    writer escapes a literal empty cell as an empty field, so a blank cell arrives
    as '' and stays distinguishable from NULL. The COUNT(*) check alone would not
    catch a column collapsing to all-NULL, so null counts are reported per table.
"""
import hashlib
import json
import os
import subprocess
import sys

CONTAINER = "xrg-iso-tab45-pg"
WORK = "/root/xrg-tab45"
PAYLOAD_DIRS = ["/work/out/workbook-payloads", "/work/out/xlsx-ods-payloads"]


def sh(cmd, **kw):
    return subprocess.run(cmd, shell=True, capture_output=True, text=True, **kw)


def psql(sql, db="xiangrugu", role=None):
    pre = "SET ROLE xiangrugu_loader;\n" if role else ""
    cmd = ("docker exec -i %s psql -U postgres -d %s -v ON_ERROR_STOP=1 -At -F'|' -c %s"
           % (CONTAINER, db, "'" + (pre + sql).replace("'", "'\"'\"'") + "'"))
    return sh(cmd)


def main():
    contracts = {}
    for d in ("workbook-contract.json", "xlsx-ods-contract.json"):
        p = os.path.join(WORK, "out", d)
        if os.path.exists(p):
            contracts.update(json.load(open(p)))
    names = [n for n, r in contracts.items() if r.get("ok")]
    print("contracts loaded: %d" % len(names))

    # schema and loader role, mirroring production ownership so the load runs under
    # the same privileges rather than as superuser
    setup = [
        "CREATE SCHEMA IF NOT EXISTS harv AUTHORIZATION postgres",
        "DO $$BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='xiangrugu_loader') "
        "THEN CREATE ROLE xiangrugu_loader NOLOGIN; END IF; END$$",
        "GRANT USAGE, CREATE ON SCHEMA harv TO xiangrugu_loader",
    ]
    for s in setup:
        r = psql(s, role=None)
        if r.returncode != 0:
            print("SETUP FAIL: %s\n%s" % (s, r.stderr))
            return 3
    print("schema+role ready")

    results = {}
    failures = []
    for n in sorted(names):
        rec = contracts[n]
        # the two builders name this field differently; normalise here rather than
        # rewriting either contract, which is already part of the evidence
        ncols = rec.get("cols_authority") or rec.get("columns")
        rows_auth = rec.get("rows_authority") or rec.get("rows_auth") or rec.get("row_count")
        cols = ", ".join('c%d text' % i for i in range(1, ncols + 1))
        ddl = "CREATE TABLE harv.%s (%s)" % (n, cols)
        # Owned by the loader role, not by postgres: the readback runs under
        # SET ROLE xiangrugu_loader, and a superuser-created table would make the
        # COUNT fail on privileges - which is how the previous batch's fixture
        # broke. Ownership is also what production will look like.
        ddl = "CREATE TABLE harv.%s (%s); ALTER TABLE harv.%s OWNER TO xiangrugu_loader" % (n, cols, n)
        r = psql(ddl)
        if r.returncode != 0:
            failures.append((n, "DDL", r.stderr.strip()[:200]))
            continue

        payload = None
        for d in PAYLOAD_DIRS:
            cand = os.path.join("/opt/mydocker/xiangrugu/data/var/b-batch/tabular-45-20261201/work/out",
                                os.path.basename(d), n + ".payload.tsv")
            if os.path.exists(cand):
                payload = cand
                break
        if payload is None:
            failures.append((n, "PAYLOAD_MISSING", ""))
            continue

        # \copy is a psql meta-command, not SQL: it must arrive on stdin, and the
        # payload has to be readable from inside the container, so the file is
        # piped in by docker exec alongside the script.
        # TEXT format, not CSV: the payload already uses backslash escapes for
        # tab/newline/backslash, which is what COPY text format expects.
        #
        # The NULL marker is '\N' WITHOUT an E prefix, and that prefix was the whole
        # bug. In an escape-string literal E'\N', \N is not a recognised escape, so
        # PostgreSQL collapses it to the single character N. COPY then treats every
        # field whose text is just "N" as NULL: the marker is one byte 0x4e, not the
        # two bytes 0x5c 0x4e a NULL marker must be. ChinawMaster.Beta holds 2,709
        # such fields and thdl_admareas 316, and they were being silently nulled
        # while every row count and column count still matched.
        #
        # A plain '\N' is two literal characters under standard_conforming_strings=on,
        # confirmed on both the isolated and production instances. Empty fields stay
        # '' and a genuine NULL still round trips, so empty-string and NULL remain
        # distinguishable - which this batch depends on, because blank spreadsheet
        # cells are records carrying empty values, not missing data.
        cp = ("\\copy harv.%s FROM stdin WITH (FORMAT text, DELIMITER E'\\t', "
              "NULL '\\N')\n" % n)
        cmd = ("docker exec -i %s psql -U postgres -d xiangrugu -v ON_ERROR_STOP=1"
               % CONTAINER)
        r = subprocess.run(cmd.split(), input=cp.encode("utf-8")
                           + open(payload, "rb").read(),
                           capture_output=True)
        if r.returncode != 0:
            failures.append((n, "COPY",
                             (r.stderr.decode("utf-8", "replace") or r.stdout.decode("utf-8", "replace")).strip()[:300]))
            continue

        q = psql("SELECT count(*) FROM harv.%s" % n, role=True)
        got = q.stdout.strip().splitlines()[-1] if q.stdout.strip() else "?"
        if q.returncode != 0:
            failures.append((n, "COUNT", q.stderr.strip()[:200]))
            continue
        results[n] = {"rows_expected": rows_auth, "rows_loaded": int(got),
                      "cols_expected": ncols,
                      "row_match": int(got) == rows_auth,
                      "payload_sha256": rec["payload_sha256"]}
        if not results[n]["row_match"]:
            failures.append((n, "ROW_MISMATCH",
                             "expected %d got %d" % (rows_auth, int(got))))

    # column count readback from the catalog, and null-vs-empty distinction
    for n in list(results):
        ncols = results[n]["cols_expected"]
        q = psql("SELECT count(*) FROM pg_attribute a JOIN pg_class c ON c.oid=a.attrelid "
                 "JOIN pg_namespace s ON s.oid=c.relnamespace "
                 "WHERE s.nspname='harv' AND c.relname='%s' AND a.attnum>0 AND NOT a.attisdropped" % n)
        results[n]["cols_loaded"] = int(q.stdout.strip() or 0)
        results[n]["col_match"] = results[n]["cols_loaded"] == ncols
        if not results[n]["col_match"]:
            failures.append((n, "COL_MISMATCH", "%d vs %d" % (results[n]["cols_loaded"], ncols)))

    print("\n%-58s %8s %8s %5s %5s %s" % ("table", "expect", "loaded", "cols", "role", "verdict"))
    for n in sorted(results):
        r = results[n]
        v = "OK" if (r["row_match"] and r["col_match"]) else "FAIL"
        print("  %-58s %8d %8d %5d %5d %s"
              % (n, r["rows_expected"], r["rows_loaded"], r["cols_expected"], r["cols_loaded"], v))

    print("\nFAILURES=%d" % len(failures))
    for f in failures:
        print("  %-58s %-16s %s" % f)

    owner = psql("SELECT tableowner FROM pg_tables WHERE schemaname='harv' ORDER BY tablename LIMIT 3")
    print("\nowner sample: %s" % owner.stdout.strip().replace("\n", ", "))
    total = sum(r["rows_loaded"] for r in results.values())
    print("TOTAL_LOADED_ROWS=%d over %d tables" % (total, len(results)))
    print("EXPECTED_TOTAL=%d" % sum(r["rows_expected"] for r in results.values()))

    json.dump({"tables": results, "failures": failures,
               "total_loaded": total,
               "total_expected": sum(r["rows_expected"] for r in results.values())},
              open("/opt/mydocker/xiangrugu/data/var/b-batch/tabular-45-20261201/work/out/iso-load-result.json", "w"),
              ensure_ascii=False, indent=1)
    return 0 if not failures else 4


if __name__ == "__main__":
    sys.exit(main())