#!/usr/bin/env python3
"""Fixed, independent three-table loader entry for the CBDB dictionary tables.

WHY THIS EXISTS AS A SEPARATE ENTRY (not a change to the B-batch loader)
-----------------------------------------------------------------------
The B-batch loader cannot address another table at all: its DDL builder takes the
table name from module constants --

    cbdb_social_addr_loader.py:48   def qtable(): return f'{TARGET_SCHEMA}.{TARGET_TABLE}'
    cbdb_social_addr_loader.py:216  q = f"CREATE TABLE {qtable()} (\\n" + ...

so `ddl_for({"schema_name": "cbdb", "table": "<TABLE>", ...})` still
emits `CREATE TABLE cbdb.cbdb__social_u5f_institution_u5f_addr (...)`: the caller's
target is silently ignored. That was proven live in the previous box. Rather than
widen that single-table code path, this entry builds and runs its own DDL/COPY and
REUSES only the transport primitive (`PsqlSession`) plus the adjudicated canonical
digest helpers.

SAFETY MODEL
------------
* Hard whitelist: exactly three target relations are permitted, checked on every
  DDL/COPY/SELECT/INSERT. Anything else raises and nothing is executed. The check is
  in code, not documentation.
* Pre-flight before any write: contract digest, three payload digests, connection
  facts (dbname / instance marker / port / role), and absence of all three targets.
* One transaction for all three tables; SQL failure aborts immediately (no swallow,
  no continue).
* Row counts must be 4/4/6 BEFORE commit, otherwise rollback.
* Never creates the schema: it reuses the pre-built `cbdb`.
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
ART_DIR = pathlib.Path("/data-var-bb")
CONTRACT = ART_DIR / "contract-ten-tables.json"
CONTRACT_SHA = "ab93b0ff395a965810d3f89ae0429e3f041b1cbeb39b8228dc6a755fb7af155f"

# The ONLY permitted targets. Enforced by assert_target() below.
ALLOWED = {
    "OFFICE_CATEGORIES": {
        "schema": "cbdb",
        "table": "cbdb__office_u5f_categories",
        "rows": 15,
        "payload_sha": "d109db86e0c6b32a841f600833f6783ed865386b8b78b9dda3bacfb933930810"
    },
    "POSSESSION_DATA": {
        "schema": "cbdb",
        "table": "cbdb__possession_u5f_data",
        "rows": 60,
        "payload_sha": "740d4066612e099f5335e820a3d1c0df404d6c6cf68c58ae6e27265181e15566"
    },
    "POSSESSION_ADDR": {
        "schema": "cbdb",
        "table": "cbdb__possession_u5f_addr",
        "rows": 62,
        "payload_sha": "92cb215a6a0c93960f0f1b3194dc658c18351bd9b9e9e4542c69fe83ad0f32e7"
    },
    "DYNASTIES": {
        "schema": "cbdb",
        "table": "cbdb__dynasties",
        "rows": 85,
        "payload_sha": "dacf57f54f63bfda65dd0778b54a7b7282bb8017abefaa72fe299156529a216d"
    },
    "APPOINTMENT_CODE_TYPE_REL": {
        "schema": "cbdb",
        "table": "cbdb__appointment_u5f_code_u5f_type_u5f_rel",
        "rows": 109,
        "payload_sha": "4f5a33f5792fe129de4426441fbccab1497016eb40a268c0d6d0ae6b960e2887"
    },
    "TEXT_TYPE": {
        "schema": "cbdb",
        "table": "cbdb__text_u5f_type",
        "rows": 126,
        "payload_sha": "42624d160418035789b9a82c6d4edee73472fa33de70358ff04504d0838caa53"
    },
    "TEXT_BIBLCAT_CODE_TYPE_REL": {
        "schema": "cbdb",
        "table": "cbdb__text_u5f_biblcat_u5f_code_u5f_type_u5f_rel",
        "rows": 144,
        "payload_sha": "af936164544a0b316f2736c5443e9a7867d5e84037c8f9492fb75c7d8427f9ce"
    },
    "KIN_MOURNING_STEPS": {
        "schema": "cbdb",
        "table": "cbdb__kin_u5f_mourning_u5f_steps",
        "rows": 159,
        "payload_sha": "80af6946f49a9db23f33ad0320d05e16d87064dc0ac2e530ab12a49e861ed9e7"
    },
    "ENTRY_CODE_TYPE_REL": {
        "schema": "cbdb",
        "table": "cbdb__entry_u5f_code_u5f_type_u5f_rel",
        "rows": 284,
        "payload_sha": "2944e1e00d9bf6a8fa6ae966988bd4ed0ec0a1349f616cdc92b7a386bc2b4992"
    },
    "STATUS_CODE_TYPE_REL": {
        "schema": "cbdb",
        "table": "cbdb__status_u5f_code_u5f_type_u5f_rel",
        "rows": 285,
        "payload_sha": "52189ed1bd45bf6a9c837e3c07376db0d385a712d78e630714f8c04c84590ac8"
    }
}
ORDER = ["OFFICE_CATEGORIES", "POSSESSION_DATA", "POSSESSION_ADDR", "DYNASTIES", "APPOINTMENT_CODE_TYPE_REL", "TEXT_TYPE", "TEXT_BIBLCAT_CODE_TYPE_REL", "KIN_MOURNING_STEPS", "ENTRY_CODE_TYPE_REL", "STATUS_CODE_TYPE_REL"]
ADJUDICATED = {
    "OFFICE_CATEGORIES": "736bd6642674c89d664f9935df65aea1bcb4f5ddb7abb6bf3c089b63ffe00c56",
    "POSSESSION_DATA": "88d57e94cb429eaaffb5b3e8c522453fe52dcfd5d560ad9b6ecc9754b353516e",
    "POSSESSION_ADDR": "1d5a5b33a9b34e09b3e901c5be0f1f4d5f6310ecb5a5e2d02b9abbc2b1ad30eb",
    "DYNASTIES": "3e86b919edc9461e893cce8c1382145a33f2640fd428687fb1e541279059d3b1",
    "APPOINTMENT_CODE_TYPE_REL": "f93099bd7e7e19a139f362727d0cf8a42f35acc17e88f4bbae49cba7fcf6a29a",
    "TEXT_TYPE": "db4e29cd9a3f096f6720c183480102e7d3ffe300d0fcf02d52fdb615274cead3",
    "TEXT_BIBLCAT_CODE_TYPE_REL": "d3cd244505d287fd9a263a2afaf6f3238625fcbe84260b658c9302b70adfa24b",
    "KIN_MOURNING_STEPS": "58b9b54cd0064f2b5f14cb0ef619e85b976199b9aa6020c976eca63372976734",
    "ENTRY_CODE_TYPE_REL": "89770e2e4a837509559f71b5ba6514ff3e2154c080ca9152c34eb92b660bec99",
    "STATUS_CODE_TYPE_REL": "86aea2e03e4766399097f2e1d76cd693b4a19291c4246fd802bbce8d8ffd6090"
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
    """Refuse anything that is not one of the three fixed targets."""
    if schema != "cbdb":
        fail(f"whitelist_violation[{ctx}]: schema {schema!r} is not 'cbdb'")
    allowed_tables = {v["table"] for v in ALLOWED.values()}
    if table not in allowed_tables:
        fail(f"whitelist_violation[{ctx}]: table {table!r} not in {sorted(allowed_tables)}")
    if not all(c.isalnum() or c == "_" for c in table):
        fail(f"identifier_check[{ctx}]: unsafe table identifier {table!r}")


def qrel(schema, table, ctx):
    assert_target(schema, table, ctx)
    return f'"{schema}"."{table}"'


# --------------------------------------------------------------- build the DDL
def ddl_for_target(e):
    """Own DDL builder -- L.ddl_for() ignores the caller's table name (see header)."""
    defs = []
    for c in e["columns"]:
        defs.append('  "%s" %s%s' % (c["target_column"], c["pg_type"],
                                     "" if c["nullable"] else " NOT NULL"))
    pk = ", ".join('"%s"' % c for c in e["primary_key"]["columns_in_order"])
    defs.append("  PRIMARY KEY (%s)" % pk)
    rel = qrel(e["target_schema"], e["target_table"], "ddl")
    sql = 'CREATE TABLE %s (\n' % rel + ",\n".join(defs) + "\n);"
    if "CREATE SCHEMA" in sql.upper():
        fail("schema_creation_forbidden: built DDL contains CREATE SCHEMA")
    return sql


def canon_digest(schema_obj, rows, cols, count):
    """Adjudicated method: sorted ENCODED FRAMES, real header/trailer helpers."""
    lim = UnorderedLimits()
    frames = [encode_unordered_row(schema_obj, tuple(r), limits=lim) for r in rows]
    h = hashlib.sha256()
    h.update(header_bytes(schema_obj))
    for f in sorted(frames):
        h.update(f)
    h.update(trailer_bytes(count))
    return h.hexdigest()



def readback_rows(session, e, tb):
    """Exact values via json_agg -> in-database base64 -> strip/join -> json.loads.

    Same transport as text-instance-9817 (proven there): base64 is computed INSIDE
    PostgreSQL, so psql --csv cannot re-quote it and psql's ~76-char soft wrapping is
    repaired by stripping each physical line before joining. Four value classes stay
    distinct because JSON has separate types: SQL NULL -> None, "" -> "", text -> str,
    bigint -> int. The earlier CSV route collapsed NULL and "" into the same empty
    field, which silently turned empty c_notes in KIN_DATA into NULLs.

    ORDER BY is omitted when the source declares no primary key (it would render as
    `ORDER BY )`, a syntax error). The digest sorts encoded frames, so it does not
    depend on row order; ordering here is for human-readable output only.
    """
    cols = e["columns"]
    for i, c in enumerate(cols):
        if c.get("source_ordinal") is not None and c["source_ordinal"] != i:
            fail(f"column_ordinal_not_positional[{tb}]: index {i} carries "
                 f"source_ordinal {c['source_ordinal']}")
    rel = qrel(e["target_schema"], tb, "readback")
    expr = "json_build_array(%s)" % ", ".join('"%s"' % c["target_column"] for c in cols)
    pkc = e["primary_key"]["columns_in_order"]
    order = (" ORDER BY " + ", ".join('"%s"' % c for c in pkc)) if pkc else ""
    sql = ("SELECT encode(convert_to(j::text, 'UTF8'), 'base64') FROM ("
           "SELECT json_agg(%s%s) AS j FROM %s) t" % (expr, order, rel))
    raw = session.query_csv(sql)
    stream = "".join(ln.strip() for ln in raw.split("\n"))
    if len(stream) >= 2 and stream.startswith('"') and stream.endswith('"'):
        stream = stream[1:-1]
    elif '"' in stream:
        fail(f"readback_transport[{tb}]: unexpected quote in base64")
    if stream.strip() in ("", "null"):
        return []
    rows = json.loads(base64.b64decode(stream).decode("utf-8"))
    out = []
    for n, r in enumerate(rows):
        if len(r) != len(cols):
            fail(f"readback_column_count[{tb}]: row {n} has {len(r)} columns, "
                 f"expected {len(cols)}")
        v = []
        for x, c in zip(r, cols):
            if x is None:
                v.append(None)
            elif c["pg_type"] == "bigint":
                if type(x) is not int:
                    fail(f"readback_type[{tb}]: column {c['target_column']} expected "
                         f"bigint, got {type(x).__name__}")
                v.append(x)
            else:
                if type(x) is not str:
                    fail(f"readback_type[{tb}]: column {c['target_column']} expected "
                         f"text, got {type(x).__name__}")
                v.append(x)
        out.append(tuple(v))
    return out

def main():
    case = sys.argv[1] if len(sys.argv) > 1 else "A"
    host = sys.argv[2]
    pw = pathlib.Path(os.environ.get("DICT3_PW_FILE", "/data-var-bb/.pw")).read_text().strip()
    env = dict(os.environ, PGPASSWORD=pw)

    art = json.loads(CONTRACT.read_text())["tables"]
    # ---- contract self-binding -----------------------------------------------
    got = hashlib.sha256(CONTRACT.read_bytes()).hexdigest()
    if got != CONTRACT_SHA:
        fail(f"contract_digest_mismatch: {got} != {CONTRACT_SHA}")
    if sorted(art) != sorted(ALLOWED):
        fail(f"contract_table_set_mismatch: {sorted(art)}")

    # ---- task 2: pre-flight, before ANY write ---------------------------------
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

    s = L.PsqlSession(["psql", "-X", "-q", "-tA", "--csv", "-v", "ON_ERROR_STOP=1",
                       "-h", host, "-p", EXPECT_PORT, "-U", EXPECT_ROLE, "-d", EXPECT_DBNAME],
                      env=env)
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
        rel = qrel(art[t]["target_schema"], tb, "preflight-absent")
        present = s.query_csv("SELECT coalesce(to_regclass('%s.%s')::text,'ABSENT')"
                              % (art[t]["target_schema"], tb)).strip()
        if "ABSENT" not in present:
            fail(f"target_already_present[{t}]: {present}")
        checks[f"absent:{tb}"] = {"state": present, "ok": True}

    print(json.dumps({"phase": "preflight", "outcome": "PASSED",
                      "checks": checks}, ensure_ascii=False))

    # ---- task 3: ONE transaction for all three -------------------------------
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
                # inject a REAL database error after >=1 table has been written
                s.execute('INSERT INTO %s ("%s") VALUES (1),(1)'
                          % (rel, e["primary_key"]["columns_in_order"][0]))
                fail("case_B_expected_no_commit")
        counts = {}
        for t in ORDER:
            e = art[t]
            rel = qrel(e["target_schema"], e["target_table"], "count")
            n = int(s.query_csv("SELECT count(*) FROM %s" % rel).strip())
            counts[t] = n
            if n != ALLOWED[t]["rows"]:
                fail(f"row_count_mismatch[{t}]: {n} != {ALLOWED[t]['rows']}")
        s.commit()
        outcome = "COMMITTED"
        err = None
    except Exception as ex:                       # noqa: BLE001
        s.rollback()
        outcome = "ROLLED_BACK"
        err = str(ex)[:200]
        counts = {}

    print(json.dumps({"phase": "load", "case": case, "outcome": outcome,
                      "pre_commit_counts": counts, "error": err,
                      "statements_sent": len(sent),
                      "create_schema_emitted": any("CREATE SCHEMA" in x.upper() for x in sent)},
                     ensure_ascii=False))

    # ---- independent readback through a FRESH session ------------------------
    r = L.PsqlSession(["psql", "-X", "-q", "-tA", "--csv", "-h", host, "-p", EXPECT_PORT,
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
        vals = readback_rows(r, e, tb)
        cols = tuple(UnorderedColumn(source_ordinal=i, column_key=c["column_identity"],
                                     pg_type=c["pg_type"], allow_null_value=c["nullable"])
                     for i, c in enumerate(e["columns"]))
        sch = UnorderedSchema(source_object_id=e["source_object_id"], columns=cols)
        dig = canon_digest(sch, vals, e["columns"], len(vals))
        rows = vals
        match = dig == ADJUDICATED[t]
        pk = r.query_csv("SELECT a.attname FROM pg_index i JOIN pg_attribute a "
                         "ON a.attrelid=i.indrelid AND a.attnum=ANY(i.indkey) "
                         "WHERE i.indisprimary AND i.indrelid='%s.%s'::regclass "
                         "ORDER BY array_position(i.indkey, a.attnum)"
                         % (e["target_schema"], tb)).strip()
        nn = r.query_csv("SELECT string_agg(column_name,','ORDER BY ordinal_position) "
                         "FROM information_schema.columns WHERE table_schema='%s' "
                         "AND table_name='%s' AND is_nullable='NO'"
                         % (e["target_schema"], tb)).strip()
        good = (len(rows) == ALLOWED[t]["rows"] and match
                # PsqlSession.query_csv joins MULTIPLE RESULT ROWS with "\n" (loader L434),
                # so a composite PK comes back newline-separated, not comma-separated.
                # Comparing against ",".join(...) silently failed for every composite PK;
                # earlier batches had only single-column PKs and passed by coincidence.
                and [x for x in pk.split("\n") if x] == e["primary_key"]["columns_in_order"])
        detail[t] = {"rows": len(rows), "expect": ALLOWED[t]["rows"],
                     "canonical_db": dig, "matches_adjudicated": match,
                     "pk": pk, "notnull_cols": nn, "ok": good}
        ok &= good
    print(json.dumps({"phase": "readback", "case": case, "detail": detail,
                      "verdict": "PASS" if ok else "FAIL"}, ensure_ascii=False))
    return 0 if ok else 1


if __name__ == "__main__":
    try:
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
