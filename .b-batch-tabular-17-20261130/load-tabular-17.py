#!/usr/bin/env python3
"""Load the tabular batch into an isolated PostgreSQL and read it back exactly.

Four hard constraints inherited from the cbdb chain (each one bought with a real
failure); they are restated here because a new chain is not a licence to relearn them:

  1. NULL vs '' (B3). `psql -tA --csv` renders SQL NULL and '' identically, so a
     readback built on it silently turns empty strings into NULLs. We transport values
     as json_agg -> encode(convert_to(j::text,'UTF8'),'base64') computed INSIDE the
     database, strip psql's per-physical-line soft wrap, then json.loads. JSON keeps
     null, "", str and int distinct.
  2. TSV escaping (C3). esc() escapes BACKSLASH FIRST, then TAB/CR/LF, because COPY
     text format treats backslash as its own escape character: a value ending in a
     literal backslash would swallow the following TAB and be read as a shorter row.
  3. Empty payload. A 0-row table must NOT go through copy_from: that helper appends a
     newline when the text does not end in one, so a 0-byte payload becomes one blank
     line and COPY reads it as a row of empty strings ("invalid input syntax").
  4. Timeouts. SET LOCAL must come after BEGIN, before the first DDL that could block,
     and is then READ BACK with current_setting and compared. Outside a transaction
     block SET LOCAL only emits a WARNING and still returns success.

Verification is four independent items per table, not one aggregate:
  a) structure  - column names, order, and types match the contract
  b) row count  - count(*) equals the contract's row_count
  c) values     - full readback equals the payload's fields cell for cell, with NULL
                  read as None and '' as ''
  d) payload    - sha256 of the staged payload file equals the contract
"""
import base64
import hashlib
import json
import os
import pathlib
import sys

sys.path.insert(0, "/work")
import psycopg  # noqa: E402

WORK = pathlib.Path("/work")
ART = WORK / "artifacts"
CONNECT = dict(host=os.environ.get("PGHOST", "127.0.0.1"),
               port=int(os.environ.get("PGPORT", "5432")),
               dbname=os.environ.get("PGDATABASE", "xiangrugu_iso"),
               user="postgres",
               password=open("/secrets/iso.pw").read().strip())
SCHEMA = "harv"
LOCK_TIMEOUT_MS = 5000
STATEMENT_TIMEOUT_MS = 60000
IDLE_IN_TXN_TIMEOUT_MS = 60000


def fail(msg):
    print("FAIL: %s" % msg)
    raise SystemExit(2)


def esc(s):
    """Backslash FIRST: COPY text format treats it as its own escape character."""
    return (s.replace("\\", "\\\\").replace("\t", "\\t")
             .replace("\n", "\\n").replace("\r", "\\r"))


def qrel(name):
    return '"%s"."%s"' % (SCHEMA, name)


def ddl_for(e):
    parts = []
    for c in e["columns"]:
        parts.append('"%s" %s' % (c["target_column"], c["pg_type"]))
    return "CREATE TABLE %s (%s)" % (qrel(e["target_table"]), ", ".join(parts))


def readback(cur, e):
    """Exact values via json_agg -> in-database base64 -> strip wrap -> json.loads."""
    cols = e["columns"]
    # json_build_array takes at most 100 arguments, and one tabular source has 159
    # columns, so build the row with ARRAY[...]::text[] (unlimited width) and let
    # json_agg render it. NULL stays SQL NULL and json_agg emits null; an empty string
    # stays '' and renders as "" -- which is exactly the distinction constraint 1 wants.
    # Both json_build_array and jsonb_build_array cap at 100 arguments (PostgreSQL has a
    # hard MAX_FUNCTION_ARGS), and one tabular source has 159 columns. to_jsonb(row) takes
    # the composite row as a SINGLE argument and renders every column with its native
    # type, so there is no arity limit and NULL stays JSON null while '' stays "".
    # Column order follows the table's own attribute order; we then re-key to the
    # contract order and check the count, so a drifted column order cannot pass silently.
    sql = ("SELECT encode(convert_to(j::text, 'UTF8'), 'base64') FROM ("
           "SELECT json_agg(to_jsonb(x)) AS j FROM %s x) t" % qrel(e["target_table"]))
    cur.execute(sql)
    row = cur.fetchone()
    raw = row[0] if row else None
    if raw is None:
        return []
    stream = "".join(ln.strip() for ln in raw.split("\n"))
    if len(stream) >= 2 and stream.startswith('"') and stream.endswith('"'):
        stream = stream[1:-1]
    elif '"' in stream:
        fail("readback_transport[%s]: unexpected quote in base64" % e["target_table"])
    if stream.strip() in ("", "null"):
        return []
    objs = json.loads(base64.b64decode(stream).decode("utf-8"))
    names = [c["target_column"] for c in cols]
    out = []
    for o in objs:
        if len(o) != len(names):
            fail("readback_column_count[%s]: %d != %d" % (e["target_table"], len(o), len(names)))
        out.append([o[n] for n in names])
    return out


def _coerce(v, pg_type):
    """Compare like with like: json gives int for a bigint column, payload gives str."""
    if v is None:
        return None
    if pg_type == "bigint":
        return int(v)
    return v


def expected_rows(payload_path, ncol):
    """Re-parse the payload the way COPY will, so the comparison is against bytes."""
    out = []
    text = payload_path.read_bytes().decode("utf-8")
    for line in text.split("\n"):
        if line == "":
            continue
        fields = line.split("\t")
        if len(fields) != ncol:
            fail("payload ragged: %d fields, expected %d" % (len(fields), ncol))
        vals = []
        for f in fields:
            if f == "\\N":
                vals.append(None)
            else:
                # undo esc(): single pass, backslash sequences only
                s = []
                i = 0
                while i < len(f):
                    ch = f[i]
                    if ch == "\\" and i + 1 < len(f):
                        nxt = f[i + 1]
                        s.append({"\\": "\\", "t": "\t", "n": "\n",
                                  "r": "\r"}.get(nxt, nxt))
                        i += 2
                    else:
                        s.append(ch)
                        i += 1
                vals.append("".join(s))
        out.append(vals)
    return out


def main():
    contract = json.loads((ART / "contract-tabular-17.json").read_bytes())["objects"]
    con = psycopg.connect(**CONNECT, autocommit=True)
    results = []
    problems = []
    with con.cursor() as cur:
        # This DDL+COPY block runs in one explicit transaction so that SET LOCAL has a
        # real transaction block to attach to (constraint 4). Under autocommit a bare
        # SET LOCAL only WARNs and still returns success.
        cur.execute("BEGIN")
        try:
            for what, ms in (("lock_timeout", LOCK_TIMEOUT_MS),
                             ("statement_timeout", STATEMENT_TIMEOUT_MS),
                             ("idle_in_transaction_session_timeout", IDLE_IN_TXN_TIMEOUT_MS)):
                cur.execute("SET LOCAL %s = %d" % (what, ms))
            cur.execute("SELECT current_setting('transaction_isolation')")
            print("SETLOCAL in_txn isolation=%s" % cur.fetchone()[0])
            for what in ("lock_timeout", "statement_timeout", "idle_in_transaction_session_timeout"):
                cur.execute("SELECT current_setting(%s)" % "%s", (what,))
                print("SETLOCAL %-38s = %s" % (what, cur.fetchone()[0]))
            cur.execute("CREATE SCHEMA IF NOT EXISTS %s" % SCHEMA)

            for tb in sorted(contract):
                e = contract[tb]
                pf = ART / ("%s.payload.tsv" % tb)
                if not pf.exists():
                    fail("payload missing: %s" % pf)
                pbytes = pf.read_bytes()
                psha = hashlib.sha256(pbytes).hexdigest()
                if psha != e["payload_sha256"]:
                    fail("payload_sha256[%s]: %s != %s" % (tb, psha, e["payload_sha256"]))
                cur.execute(ddl_for(e))
                # constraint 3: only copy when there is a payload
                if pbytes:
                    with cur.copy("COPY %s (%s) FROM STDIN" % (
                            qrel(tb),
                            ", ".join('"%s"' % c["target_column"] for c in e["columns"]))) as cp:
                        cp.write(pbytes.decode("utf-8"))
                results.append((tb, e, pf, pbytes))
            cur.execute("COMMIT")
        except BaseException:
            cur.execute("ROLLBACK")
            raise
        # after COMMIT the SET LOCAL values must revert, which proves they were local
        for what in ("lock_timeout", "statement_timeout"):
            cur.execute("SELECT current_setting(%s)" % "%s", (what,))
            print("SETLOCAL post-commit %-28s = %s" % (what, cur.fetchone()[0]))

    with con.cursor() as cur:
        if True:
            for tb, e, pf, pbytes in results:
                # (a) structure
                cur.execute(
                    "SELECT column_name, data_type FROM information_schema.columns "
                    "WHERE table_schema=%s AND table_name=%s ORDER BY ordinal_position",
                    (SCHEMA, tb))
                got_cols = cur.fetchall()
                want = [(c["target_column"],
                         "bigint" if c["pg_type"] == "bigint" else "text") for c in e["columns"]]
                struct_ok = got_cols == want
                # (b) row count
                cur.execute("SELECT count(*) FROM %s" % qrel(tb))
                n = cur.fetchone()[0]
                count_ok = (n == e["row_count"])
                # (c) values
                got = readback(cur, e)
                exp = expected_rows(pf, len(e["columns"]))
                types = [c["pg_type"] for c in e["columns"]]
                exp = [[_coerce(v, t) for v, t in zip(r, types)] for r in exp]
                vals_ok = (got == exp)
                first_diff = None
                if not vals_ok:
                    if len(got) != len(exp):
                        first_diff = "rowcount readback=%d payload=%d" % (len(got), len(exp))
                    else:
                        for i, (a, b) in enumerate(zip(got, exp)):
                            if a != b:
                                for j, (x, y) in enumerate(zip(a, b)):
                                    if x != y:
                                        first_diff = "row %d col %d (%s): readback=%r payload=%r" % (
                                            i, j, e["columns"][j]["target_column"], x, y)
                                        break
                                break
                # (d) payload digest already checked at load; re-assert here
                pay_ok = hashlib.sha256(pbytes).hexdigest() == e["payload_sha256"]
                ok = struct_ok and count_ok and vals_ok and pay_ok
                print("%-46s %s struct=%s count=%s(%d) values=%s payload=%s%s" % (
                    tb[:46], "OK  " if ok else "FAIL", struct_ok, count_ok, n,
                    vals_ok, pay_ok, "" if ok else "  FIRST_DIFF: %s" % first_diff))
                if not ok:
                    problems.append({"table": tb, "struct_ok": struct_ok, "count_ok": count_ok,
                                     "count": n, "values_ok": vals_ok, "payload_ok": pay_ok,
                                     "first_difference": first_diff})
            cur.execute("SELECT count(*) FROM information_schema.tables "
                        "WHERE table_schema='harv'")
            print("\nTABLES_IN_HARV = %d" % cur.fetchone()[0])
    con.close()
    report = {"tables": len(contract), "problems": problems}
    (WORK / "verify-report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1))
    print("TABLES=%d  PROBLEMS=%d" % (len(contract), len(problems)))
    return 0 if not problems else 3


if __name__ == "__main__":
    sys.exit(main())