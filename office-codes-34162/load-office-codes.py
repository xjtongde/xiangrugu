#!/usr/bin/env python3
"""ISOLATED loader entry for OFFICE_CODES (34162 rows x 11 columns).

Structure is taken from .batch8-8474-20261129/load-batch8-8474.py (already proven in
isolation) and narrowed to ONE table. This entry never touches production: it connects
only to the host/IP given on the command line, inside a throw-away network.

SAFETY MODEL
------------
* Hard whitelist: exactly one target relation is permitted, checked on every
  DDL/COPY/SELECT. Anything else raises before execution.
* Pre-flight in the SAME session that writes: contract digest, payload digest and row
  count, connection facts (dbname / port / role / instance marker), and absence of the
  target table.
* ONE transaction for the whole table; any SQL error aborts and rolls back.
* Row count is checked BEFORE commit; a mismatch triggers rollback.
* Never creates the schema: it reuses the pre-built `cbdb`.

VALUE READBACK (proven route, not reinvented)
---------------------------------------------
`json_agg(json_build_array(<cols in source_ordinal order>) ORDER BY <pk>)` produces ONE
JSON document, base64-encoded INSIDE PostgreSQL so psql --csv cannot re-quote it, then
the client strips the CSV quoting and psql's ~76-char soft wrapping before json.loads.
Result: bigint stays int, SQL NULL stays None, "" stays "", a literal backslash+N stays
the two characters. NULL is decided by the database alone.
"""
import base64
import csv
import hashlib
import json
import os
import pathlib
import sys

sys.path.insert(0, "/app/datamgmt/src")
from xiangrugu_datamgmt import cbdb_social_addr_loader as L  # noqa: E402
from xiangrugu_datamgmt.unordered_values import (  # noqa: E402
    UnorderedSchema, UnorderedColumn, UnorderedLimits,
    header_bytes, trailer_bytes, encode_unordered_row)

# ------------------------------------------------------------------ fixed inputs
ART_DIR = pathlib.Path("/data-var-oc")
CONTRACT = ART_DIR / "contract-office-codes.json"
CONTRACT_SHA = "c98a0b6dc8c9603a021af8a64f3c13b2f0f8dfa257ce7952cbc53007f2d14a22"

TABLE = "OFFICE_CODES"
ALLOWED = {
    TABLE: {
        "schema": "cbdb",
        "table": "cbdb__office_u5f_codes",
        "rows": 34162,
        "cols": 11,
        "payload_sha": "28ac7137915e681899ee0b4e6215e9e614e1b949951932be61d7cabe011b29ec",
    }
}
ORDER = [TABLE]
ADJUDICATED = {
    TABLE: "b3b3b8a26932a3804b77ae2f5ff01bab45228cdb505a6b6da26835ddb0d2c415",
}
EXPECT_DBNAME = "xiangrugu"
EXPECT_PORT = "5432"
EXPECT_ROLE = "xrg_loader"


class GateError(Exception):
    pass


def fail(msg):
    raise GateError(msg)


# ------------------------------------------------------------ whitelist hard check
def assert_target(schema, table, ctx):
    if schema != "cbdb":
        fail(f"whitelist_violation[{ctx}]: schema {schema!r} is not 'cbdb'")
    allowed_tables = {v["table"] for v in ALLOWED.values()}
    if table not in allowed_tables:
        fail(f"whitelist_violation[{ctx}]: table {table!r} not allowlisted")
    if not all(c.isalnum() or c == "_" for c in table):
        fail(f"identifier_check[{ctx}]: unsafe identifier {table!r}")


def qrel(schema, table, ctx):
    assert_target(schema, table, ctx)
    return f'"{schema}"."{table}"'


# --------------------------------------------------------------- build the DDL
def ddl_for_target(e):
    defs = ['  "%s" %s%s' % (c["target_column"], c["pg_type"],
                             "" if c["nullable"] else " NOT NULL")
            for c in e["columns"]]
    defs.append("  PRIMARY KEY (%s)" % ", ".join(
        '"%s"' % c for c in e["primary_key"]["columns_in_order"]))
    rel = qrel(e["target_schema"], e["target_table"], "ddl")
    sql = "CREATE TABLE %s (\n" % rel + ",\n".join(defs) + "\n);"
    if "CREATE SCHEMA" in sql.upper():
        fail("schema_creation_forbidden")
    return sql


def canon_digest(schema_obj, rows, count):
    """Adjudicated method: sorted ENCODED FRAMES over the WHOLE row, not by PK."""
    lim = UnorderedLimits()
    frames = [encode_unordered_row(schema_obj, tuple(r), limits=lim) for r in rows]
    h = hashlib.sha256()
    h.update(header_bytes(schema_obj))
    for f in sorted(frames):
        h.update(f)
    h.update(trailer_bytes(count))
    return h.hexdigest()


# ------------------------------------------------------------- value readback
def contract_column_order(e):
    """Column order = source ordinal order (array position), asserted to be positional."""
    cols = e["columns"]
    for i, c in enumerate(cols):
        if c.get("source_ordinal") is not None and c["source_ordinal"] != i:
            fail(f"column_ordinal_not_positional[{e['target_table']}]: "
                 f"index {i} carries source_ordinal {c['source_ordinal']}")
    return cols


def readback_rows(session, e):
    """Exact values via json_agg(json_build_array(...) ORDER BY pk) -> base64 -> json.loads.

    This table has NO double precision columns (3 bigint + 8 text only), so a JSON number
    can only ever be a bigint: json_build_array carries it as an integer and json.loads
    returns a Python int, exact. A JSON document also keeps NULL, "" and a literal
    backslash-N distinct, because the database decides them.

    The base64 is produced INSIDE PostgreSQL so psql --csv cannot re-quote the payload, and
    the client repairs psql's ~76-char soft wrapping before json.loads.
    """
    cols = contract_column_order(e)
    rel = qrel(e["target_schema"], e["target_table"], "readback")
    pkc = e["primary_key"]["columns_in_order"]
    order = ", ".join('"%s"' % c for c in pkc)
    expr = "json_build_array(%s)" % ", ".join('"%s"' % c["target_column"] for c in cols)
    sql = ("SELECT encode(convert_to(j::text,'UTF8'),'base64') FROM ("
           "SELECT json_agg(%s ORDER BY %s) AS j FROM %s) t" % (expr, order, rel))
    stream = "".join(x.strip() for x in session.query_csv(sql).split("\n") if x.strip())
    if len(stream) >= 2 and stream.startswith('"') and stream.endswith('"'):
        stream = stream[1:-1]
    elif '"' in stream:
        fail(f"readback_transport[{e['target_table']}]: unexpected quote in base64")
    rows = ([tuple(x) for x in json.loads(base64.b64decode(stream).decode("utf-8"))]
            if stream else [])
    meta = {"order_by": pkc,
            "column_order": [c["target_column"] for c in cols],
            "transport": "base64(json_agg(json_build_array(...) ORDER BY pk)), "
                         "psql line-wrap repaired",
            "double_columns": []}
    return rows, meta


def contract_schema(e):
    cols = contract_column_order(e)
    return UnorderedSchema(
        source_object_id=e["source_object_id"],
        columns=tuple(UnorderedColumn(source_ordinal=i,
                                      column_key=c["column_identity"],
                                      pg_type=c["pg_type"],
                                      allow_null_value=c["nullable"])
                      for i, c in enumerate(cols)))


def decode_payload_value(cell):
    """Reverse the TAB/CR/LF escaping written by build-artifacts.py."""
    out, i = [], 0
    while i < len(cell):
        ch = cell[i]
        if ch == "\\" and i + 1 < len(cell):
            nxt = cell[i + 1]
            if nxt == "t":
                out.append("\t"); i += 2; continue
            if nxt == "n":
                out.append("\n"); i += 2; continue
            if nxt == "r":
                out.append("\r"); i += 2; continue
        out.append(ch)
        i += 1
    return "".join(out)


def expected_rows_from_payload(t, e):
    cols = contract_column_order(e)
    ncols = len(cols)
    rows = []
    for line in (ART_DIR / ("%s.payload.tsv" % t)).read_bytes().decode("utf-8").split("\n"):
        if line == "":
            continue
        cells = line.split("\t")
        if len(cells) != ncols:
            fail(f"payload_field_count[{t}]: {len(cells)} != {ncols}")
        row = []
        for c, cell in zip(cols, cells):
            if cell == "\\N":
                row.append(None)
            else:
                row.append(decode_payload_value(cell))
        rows.append(tuple(row))
    return rows


def copy_bytes_for(t, e):
    """The archived payload is already valid COPY text for this table.

    OFFICE_CODES has only bigint and text columns, so every non-NULL cell is exactly what
    COPY expects: a bare integer for bigint, a TAB/CR/LF-escaped string for text, and the
    four bytes backslash-N for NULL. There is no float transport to convert (contrast the
    ADDR_CODES batch, which needed f:/float.hex() -> repr()). Returning the bytes unchanged
    keeps the COPY input hash identical to the payload hash, so the same digest that was
    checked against ALLOWED[t]["payload_sha"] is the digest of what COPY receives.
    """
    raw = (ART_DIR / ("%s.payload.tsv" % t)).read_bytes()
    if hashlib.sha256(raw).hexdigest() != ALLOWED[t]["payload_sha"]:
        fail(f"copy_bytes_digest[{t}]: payload changed after verification")
    return raw


def first_difference(t, db_rows, e):
    """First differing (row, column) with expected and actual values."""
    exp = expected_rows_from_payload(t, e)
    cols = contract_column_order(e)
    names = [c["target_column"] for c in cols]
    pk_names = e["primary_key"]["columns_in_order"]
    pk_idx = [names.index(n) for n in pk_names]
    db_by_pk = {tuple(r[i] for i in pk_idx): r for r in db_rows}
    exp_by_pk = {tuple(r[i] for i in pk_idx): r for r in exp}
    for key in sorted(exp_by_pk):
        if key not in db_by_pk:
            return {"kind": "row_missing_in_db", "pk": dict(zip(pk_names, key))}
        have, want = db_by_pk[key], exp_by_pk[key]
        for i, name in enumerate(names):
            if type(have[i]) is not type(want[i]) or have[i] != want[i]:
                return {"kind": "value_mismatch", "pk": dict(zip(pk_names, key)),
                        "table": t, "column": name, "column_index": i,
                        "expect": repr(want[i]), "expect_type": type(want[i]).__name__,
                        "actual": repr(have[i]), "actual_type": type(have[i]).__name__}
    for key in sorted(db_by_pk):
        if key not in exp_by_pk:
            return {"kind": "row_unexpected_in_db", "pk": dict(zip(pk_names, key))}
    return None


def null_empty_census(t, db_rows, e):
    """Per-column NULL count and (text columns only) empty-string count, source vs db.

    Kept separate from first_difference on purpose: a table can have the same TOTAL number
    of NULLs and still have moved one NULL from column A to column B. This compares per
    column, and only counts "" for text columns -- for a bigint column `= ''` is not even a
    legal comparison, so including it would raise instead of measuring.
    """
    exp = expected_rows_from_payload(t, e)
    cols = contract_column_order(e)
    out = {}
    bad = []
    for i, c in enumerate(cols):
        is_text = c["pg_type"] == "text"
        d_null = sum(1 for r in db_rows if r[i] is None)
        s_null = sum(1 for r in exp if r[i] is None)
        rec = {"type": c["pg_type"], "source_nulls": s_null, "target_nulls": d_null}
        if d_null != s_null:
            bad.append(c["target_column"])
        if is_text:
            d_empty = sum(1 for r in db_rows if r[i] == "")
            s_empty = sum(1 for r in exp if r[i] == "")
            rec["source_empty"] = s_empty
            rec["target_empty"] = d_empty
            rec["empty_counted"] = True
            if d_empty != s_empty:
                bad.append(c["target_column"] + ":empty")
        else:
            rec["empty_counted"] = False      # bigint: no empty-string notion
        out[c["target_column"]] = rec
    return out, bad


# ---------------------------------------------------- five-value self-test
SELFTEST_SCHEMA = "cbdb"
SELFTEST_TABLE = "zz_xrg_selftest_oc_five_values"
SELFTEST_CASE = {
    "text_with_tab_cr_lf": ("text", "\t\r\n", "\t\r\n"),
    "null": ("text", None, None),
    "empty_string": ("text", "", ""),
    "literal_backslash_N": ("text", "\\N", "\\N"),
    "bigint_negative": ("bigint", -10000, -10000),
}


def selftest(host):
    pw = pathlib.Path(os.environ.get("XRG_PW_FILE", "/data-var-oc/.pw")).read_text().strip()
    env = dict(os.environ, PGPASSWORD=pw)
    s = L.PsqlSession(["psql", "-h", host, "-p", EXPECT_PORT, "-U", EXPECT_ROLE,
                       "-d", EXPECT_DBNAME], env=env)
    e = {"source_object_id": "0" * 64, "target_schema": SELFTEST_SCHEMA,
         "target_table": SELFTEST_TABLE, "columns": [], "primary_key": {"columns_in_order": []}}
    for i, (label, (pg_type, _v, _w)) in enumerate(SELFTEST_CASE.items()):
        e["columns"].append({"target_column": "c%02d_%s" % (i, label),
                             "column_identity": ("%064x" % (i + 1)),
                             "pg_type": pg_type, "nullable": True})
    names = [c["target_column"] for c in e["columns"]]
    e["primary_key"]["columns_in_order"] = [names[4]]
    results = {}
    meta_out = {}
    ALLOWED[SELFTEST_TABLE] = {"schema": SELFTEST_SCHEMA, "table": SELFTEST_TABLE,
                               "rows": 1, "cols": len(names), "payload_sha": None}
    try:
        assert_target(SELFTEST_SCHEMA, SELFTEST_TABLE, "selftest-register")
        reg = s.query_csv("SELECT coalesce(to_regclass('%s.%s')::text,'ABSENT')"
                          % (SELFTEST_SCHEMA, SELFTEST_TABLE)).strip()
        if "ABSENT" not in reg:
            s.execute('DROP TABLE "%s"."%s" CASCADE'
                      % (SELFTEST_SCHEMA, SELFTEST_TABLE))
        ddl = ['CREATE TABLE "%s"."%s" (' % (SELFTEST_SCHEMA, SELFTEST_TABLE)]
        ddl.append(",\n".join('  "%s" %s' % (c["target_column"], c["pg_type"])
                              for c in e["columns"]))
        ddl.append(")")
        s.execute("\n".join(ddl))

        def copy_escape(v):
            return (v.replace("\\", "\\\\").replace("\t", "\\t")
                     .replace("\n", "\\n").replace("\r", "\\r"))

        cells = []
        for label, (pg_type, v, _w) in SELFTEST_CASE.items():
            if v is None:
                cells.append("\\N")
            elif isinstance(v, str):
                cells.append(copy_escape(v))
            else:
                cells.append(str(v))
        rel = '"%s"."%s"' % (SELFTEST_SCHEMA, SELFTEST_TABLE)
        s.copy_from(rel, ("\t".join(cells) + "\n").encode("utf-8"))
        truth = s.query_csv("SELECT " + ", ".join(
            "coalesce(octet_length(convert_to(\"%s\"::text,'UTF8'))::text,'NULL')"
            % c["target_column"] for c in e["columns"]) + " FROM " + rel)
        rows, meta = readback_rows(s, e)
        if len(rows) != 1:
            fail(f"selftest_row_count: expected 1, got {len(rows)}")
        got = rows[0]
        for i, (label, (_t, v, want)) in enumerate(SELFTEST_CASE.items()):
            have = got[i]
            ok = have == want and type(have) is type(want)
            results[label] = {"want": repr(want), "want_type": type(want).__name__,
                              "got": repr(have), "got_type": type(have).__name__,
                              "ok": ok}
        meta_out = dict(meta)
        meta_out["stored_octet_lengths"] = truth.strip()
    finally:
        try:
            reg = s.query_csv("SELECT coalesce(to_regclass('%s.%s')::text,'ABSENT')"
                              % (SELFTEST_SCHEMA, SELFTEST_TABLE)).strip()
            if "ABSENT" not in reg:
                s.execute('DROP TABLE "%s"."%s" CASCADE'
                          % (SELFTEST_SCHEMA, SELFTEST_TABLE))
        except Exception:                              # noqa: BLE001
            pass
        ALLOWED.pop(SELFTEST_TABLE, None)
        s.close()
    passed = bool(results) and all(r["ok"] for r in results.values())
    print(json.dumps({"phase": "selftest_five_values", "results": results,
                      "readback": meta_out,
                      "verdict": "PASS" if passed else "FAIL"}, ensure_ascii=False))
    return 0 if passed else 1


def main():
    case = sys.argv[1] if len(sys.argv) > 1 else "A"
    host = sys.argv[2]
    pw = pathlib.Path(os.environ.get("XRG_PW_FILE", "/data-var-oc/.pw")).read_text().strip()
    env = dict(os.environ, PGPASSWORD=pw)

    art = json.loads(CONTRACT.read_text())["tables"]
    got = hashlib.sha256(CONTRACT.read_bytes()).hexdigest()
    if got != CONTRACT_SHA:
        fail(f"contract_digest_mismatch: {got} != {CONTRACT_SHA}")
    if sorted(art) != sorted(ALLOWED):
        fail(f"contract_table_set_mismatch: {sorted(art)}")

    checks = {}
    for t in ORDER:
        pf = ART_DIR / f"{t}.payload.tsv"
        d = hashlib.sha256(pf.read_bytes()).hexdigest()
        if d != ALLOWED[t]["payload_sha"]:
            fail(f"payload_digest_mismatch[{t}]: {d} != {ALLOWED[t]['payload_sha']}")
        n = len(pf.read_bytes().decode().splitlines())
        if n != ALLOWED[t]["rows"]:
            fail(f"payload_line_count_mismatch[{t}]: {n} != {ALLOWED[t]['rows']}")
        checks[f"payload:{t}"] = {"sha256": d, "lines": n, "ok": True}
        if art[t]["source_canonical_sha256"] != ADJUDICATED[t]:
            fail(f"adjudicated_digest_drift[{t}]")
        if len(art[t]["columns"]) != ALLOWED[t]["cols"]:
            fail(f"column_count_mismatch[{t}]")

    s = L.PsqlSession(["psql", "-v", "ON_ERROR_STOP=1", "-h", host, "-p", EXPECT_PORT,
                       "-U", EXPECT_ROLE, "-d", EXPECT_DBNAME], env=env)
    db = s.query_csv("SELECT current_database()").strip()
    port = s.query_csv("SHOW port").strip()
    role = s.query_csv("SELECT current_user").strip()
    marker = s.query_csv("SELECT instance_id FROM public.xrg_instance_marker LIMIT 1").strip()
    if db != EXPECT_DBNAME:
        fail(f"dbname_mismatch: {db}")
    if port != EXPECT_PORT:
        fail(f"port_mismatch: {port}")
    if role != EXPECT_ROLE:
        fail(f"role_mismatch: {role}")
    checks["connection"] = {"dbname": db, "port": port, "role": role,
                            "instance_marker": marker, "ok": True}

    for t in ORDER:
        tb = art[t]["target_table"]
        present = s.query_csv("SELECT coalesce(to_regclass('%s.%s')::text,'ABSENT')"
                              % (art[t]["target_schema"], tb)).strip()
        if "ABSENT" not in present:
            fail(f"target_already_present[{t}]: {present}")
        checks[f"absent:{tb}"] = {"state": present, "ok": True}

    print(json.dumps({"phase": "preflight", "outcome": "PASSED", "checks": checks},
                     ensure_ascii=False))

    sent = []
    s.begin()
    try:
        for t in ORDER:
            e = art[t]
            sql = ddl_for_target(e)
            sent.append(sql)
            s.execute(sql)
            rel = qrel(e["target_schema"], e["target_table"], "copy")
            s.copy_from(rel, copy_bytes_for(t, e))
            if case == "B":
                # a REAL database error, raised by the database itself (not an injection
                # switch): duplicate PK violates the primary key of the table just loaded.
                pk0 = e["primary_key"]["columns_in_order"][0]
                s.execute('INSERT INTO %s ("%s") SELECT "%s" FROM %s LIMIT 1'
                          % (rel, pk0, pk0, rel))
        counts = {}
        for t in ORDER:
            rel = qrel(art[t]["target_schema"], art[t]["target_table"], "count")
            n = int(s.query_csv("SELECT count(*) FROM %s" % rel).strip())
            counts[t] = n
            if n != ALLOWED[t]["rows"]:
                fail(f"row_count_mismatch[{t}]: {n} != {ALLOWED[t]['rows']}")
        s.commit()
        outcome, err = "COMMITTED", None
    except Exception as ex:                       # noqa: BLE001
        s.rollback()
        outcome, err = "ROLLED_BACK", str(ex)[:300]
        counts = {}

    print(json.dumps({"phase": "load", "case": case, "outcome": outcome,
                      "pre_commit_counts": counts, "error": err,
                      "statements_sent": len(sent),
                      "create_schema_emitted": any("CREATE SCHEMA" in x.upper() for x in sent)},
                     ensure_ascii=False))

    # ---- independent readback through a FRESH session ------------------------
    r = L.PsqlSession(["psql", "-h", host, "-p", EXPECT_PORT,
                       "-U", EXPECT_ROLE, "-d", EXPECT_DBNAME], env=env)
    ok = True
    detail = {}
    for t in ORDER:
        e = art[t]
        tb = e["target_table"]
        reg = r.query_csv("SELECT coalesce(to_regclass('%s.%s')::text,'ABSENT')"
                          % (e["target_schema"], tb)).strip()
        if case == "B":
            gone = "ABSENT" in reg
            detail[t] = {"absent_after_rollback": gone}
            ok &= gone
            continue
        if "ABSENT" in reg:
            detail[t] = {"present": False}
            ok = False
            continue
        rows, meta = readback_rows(r, e)
        sch = contract_schema(e)
        dig = canon_digest(sch, rows, len(rows))
        match = dig == ADJUDICATED[t]
        pk = r.query_csv("SELECT a.attname FROM pg_index i JOIN pg_attribute a "
                         "ON a.attrelid=i.indrelid AND a.attnum=ANY(i.indkey) "
                         "WHERE i.indisprimary AND i.indrelid='%s.%s'::regclass "
                         "ORDER BY array_position(i.indkey, a.attnum)"
                         % (e["target_schema"], tb)).strip()
        ncols = int(r.query_csv(
            "SELECT count(*) FROM information_schema.columns WHERE table_schema='%s' "
            "AND table_name='%s'" % (e["target_schema"], tb)).strip())
        pk_actual = [x for x in pk.split("\n") if x]
        pk_expect = e["primary_key"]["columns_in_order"]
        pk_ok = pk_actual == pk_expect
        first_diff = None if match else first_difference(t, rows, e)
        census, census_bad = null_empty_census(t, rows, e)
        census_ok = not census_bad
        good = (len(rows) == ALLOWED[t]["rows"] and match and pk_ok
                and ncols == ALLOWED[t]["cols"] and census_ok)
        detail[t] = {"rows": len(rows), "expect": ALLOWED[t]["rows"],
                     "cols": ncols, "expect_cols": ALLOWED[t]["cols"],
                     "canonical_db": dig, "matches_adjudicated": match,
                     "pk_actual": pk_actual, "pk_expect": pk_expect, "pk_ok": pk_ok,
                     "order_by": meta["order_by"], "first_difference": first_diff,
                     "null_empty_census": census, "census_bad_columns": census_bad,
                     "census_ok": census_ok,
                     "ok": good}
        ok &= good
    print(json.dumps({"phase": "readback", "case": case, "detail": detail,
                      "verdict": "PASS" if ok else "FAIL"}, ensure_ascii=False))
    return 0 if ok else 1


if __name__ == "__main__":
    try:
        if len(sys.argv) > 1 and sys.argv[1] == "--selftest":
            sys.exit(selftest(sys.argv[2]))
        rc = main()
    except GateError as ge:
        print(json.dumps({"phase": "gate", "outcome": "REFUSED", "reason": str(ge)},
                         ensure_ascii=False))
        sys.exit(4)
    except Exception as ex:                       # noqa: BLE001
        print(json.dumps({"phase": "error", "outcome": "ERROR", "detail": str(ex)[:300]},
                         ensure_ascii=False))
        sys.exit(3)
    sys.exit(rc)