#!/usr/bin/env python3
"""ISOLATED loader entry for TEXT_INSTANCE_DATA (9817 rows x 31 columns).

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
ART_DIR = pathlib.Path("/data-var-ti")
CONTRACT = ART_DIR / "contract-text-instance.json"
CONTRACT_SHA = "67409ac66d74244b6b49cfce7de8c5ae4c35a7c18eab3a38ead6a92000a2e1c3"

TABLE = "TEXT_INSTANCE_DATA"
ALLOWED = {
    TABLE: {
        "schema": "cbdb",
        "table": "cbdb__text_u5f_instance_u5f_data",
        "rows": 9817,
        "cols": 31,
        "payload_sha": "0be73b0122a52e34206f61ec2a2feb6c1651ea262b7e3d557cb691eed8f19f2b",
    }
}
ORDER = [TABLE]
ADJUDICATED = {
    TABLE: "8d0d31e5c3a228bdf01d39a4366154060f30dae79e672ca494278d4339dbc79e",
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
    """Exact values via json_agg(json_build_array(...)) -> base64 -> strip/join -> loads."""
    cols = contract_column_order(e)
    rel = qrel(e["target_schema"], e["target_table"], "readback")
    pkc = e["primary_key"]["columns_in_order"]
    expr = "json_build_array(%s)" % ", ".join('"%s"' % c["target_column"] for c in cols)
    order = ", ".join('"%s"' % c for c in pkc)
    sql = ("SELECT encode(convert_to(j::text, 'UTF8'), 'base64') FROM ("
           "SELECT json_agg(%s ORDER BY %s) AS j FROM %s) t" % (expr, order, rel))
    raw = session.query_csv(sql)
    stream = "".join(ln.strip() for ln in raw.split("\n"))
    if len(stream) >= 2 and stream.startswith('"') and stream.endswith('"'):
        stream = stream[1:-1]
    elif '"' in stream:
        fail(f"readback_transport[{e['target_table']}]: unexpected quote in base64")
    if stream.strip() in ("", "null"):
        rows = []
    else:
        rows = [tuple(x) for x in json.loads(base64.b64decode(stream).decode("utf-8"))]
    meta = {"order_by": pkc, "column_order": [c["target_column"] for c in cols],
            "transport": "base64(json_agg(json_build_array)), line-wrap repaired"}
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
            row.append(None if cell == "\\N" else decode_payload_value(cell))
        rows.append(tuple(row))
    return rows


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


# ------------------------------------------------------- four-value self-test
SELFTEST_SCHEMA = "cbdb"
SELFTEST_TABLE = "zz_xrg_selftest_ti_four_values"
SELFTEST_CASE = {
    "text_with_tab_cr_lf": ("text", "\t\r\n", "\t\r\n"),
    "null": ("text", None, None),
    "empty_string": ("text", "", ""),
    "literal_backslash_N": ("text", "\\N", "\\N"),
    "bigint_negative": ("bigint", -10000, -10000),
}


def selftest(host):
    pw = pathlib.Path(os.environ.get("XRG_PW_FILE", "/data-var-ti/.pw")).read_text().strip()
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
        s.execute('DROP TABLE IF EXISTS "%s"."%s" CASCADE'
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
        for label, (_t, v, _w) in SELFTEST_CASE.items():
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
        for i, (label, (_t, _v, want)) in enumerate(SELFTEST_CASE.items()):
            have = got[i]
            results[label] = {"want": repr(want), "want_type": type(want).__name__,
                              "got": repr(have), "got_type": type(have).__name__,
                              "ok": have == want and type(have) is type(want)}
        meta_out = dict(meta)
        meta_out["stored_octet_lengths"] = truth.strip()
    finally:
        try:
            s.execute('DROP TABLE IF EXISTS "%s"."%s" CASCADE'
                      % (SELFTEST_SCHEMA, SELFTEST_TABLE))
        except Exception:                              # noqa: BLE001
            pass
        ALLOWED.pop(SELFTEST_TABLE, None)
        s.close()
    passed = bool(results) and all(r["ok"] for r in results.values())
    print(json.dumps({"phase": "selftest_four_values", "results": results,
                      "readback": meta_out,
                      "verdict": "PASS" if passed else "FAIL"}, ensure_ascii=False))
    return 0 if passed else 1


def main():
    case = sys.argv[1] if len(sys.argv) > 1 else "A"
    host = sys.argv[2]
    pw = pathlib.Path(os.environ.get("XRG_PW_FILE", "/data-var-ti/.pw")).read_text().strip()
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
            data = (ART_DIR / f"{t}.payload.tsv").read_bytes()
            s.copy_from(rel, data)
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
        good = (len(rows) == ALLOWED[t]["rows"] and match and pk_ok
                and ncols == ALLOWED[t]["cols"])
        detail[t] = {"rows": len(rows), "expect": ALLOWED[t]["rows"],
                     "cols": ncols, "expect_cols": ALLOWED[t]["cols"],
                     "canonical_db": dig, "matches_adjudicated": match,
                     "pk_actual": pk_actual, "pk_expect": pk_expect, "pk_ok": pk_ok,
                     "order_by": meta["order_by"], "first_difference": first_diff,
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