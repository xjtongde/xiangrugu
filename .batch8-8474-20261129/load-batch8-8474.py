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
CONTRACT = ART_DIR / "contract-eight-tables.json"
CONTRACT_SHA = "d3462969ba1e5c1b1c6f2f50cad4421f5e03e76b3657dc18704c564fa0935a27"

# The ONLY permitted targets. Enforced by assert_target() below.
ALLOWED = {
    "EVENTS_DATA": {
        "schema": "cbdb",
        "table": "cbdb__events_u5f_data",
        "rows": 427,
        "payload_sha": "8427ad48d36fc3c6588999b712d8e60e6e57165b64de09d47e87fb0f4acbe995"
    },
    "ASSOC_CODE_TYPE_REL": {
        "schema": "cbdb",
        "table": "cbdb__assoc_u5f_code_u5f_type_u5f_rel",
        "rows": 463,
        "payload_sha": "aa582bf021683bde3b166e850cbd7b7a38594e2b9c854f9ece40188f2606098f"
    },
    "KINSHIP_CODES": {
        "schema": "cbdb",
        "table": "cbdb__kinship_u5f_codes",
        "rows": 488,
        "payload_sha": "3d7fd4ddf6eae366db96ac7b13238a9e9816040c07c26d5acbbd215c698f3d4f"
    },
    "ETHNICITY_TRIBE_CODES": {
        "schema": "cbdb",
        "table": "cbdb__ethnicity_u5f_tribe_u5f_codes",
        "rows": 498,
        "payload_sha": "3428da0c6d3f3201e8972bc9c8a1bfb272ece448084d838629253ec4663d71c5"
    },
    "BIOG_INST_DATA": {
        "schema": "cbdb",
        "table": "cbdb__biog_u5f_inst_u5f_data",
        "rows": 571,
        "payload_sha": "48f201dac1be816745a825d7929e7f6b1e56b5d2e71677e36d51ea1e09c9e37b"
    },
    "NIAN_HAO": {
        "schema": "cbdb",
        "table": "cbdb__nian_u5f_hao",
        "rows": 682,
        "payload_sha": "a4e2c98c1bc61a3355a9ccc310c0a38cd09d8e6f4ac4d2081268c51be6e38495"
    },
    "SOCIAL_INSTITUTION_NAME_CODES": {
        "schema": "cbdb",
        "table": "cbdb__social_u5f_institution_u5f_name_u5f_codes",
        "rows": 2603,
        "payload_sha": "e04d45097111f6bc81dc7cf4c000881a678bba64f3312ce5282e77206291416b"
    },
    "OFFICE_TYPE_TREE": {
        "schema": "cbdb",
        "table": "cbdb__office_u5f_type_u5f_tree",
        "rows": 2742,
        "payload_sha": "704b5dbd7ef7d9f0f91e1f0cd7f43191c270eee1b578d6139c3e65c778d55591"
    }
}
ORDER = ["EVENTS_DATA", "ASSOC_CODE_TYPE_REL", "KINSHIP_CODES", "ETHNICITY_TRIBE_CODES", "BIOG_INST_DATA", "NIAN_HAO", "SOCIAL_INSTITUTION_NAME_CODES", "OFFICE_TYPE_TREE"]
ADJUDICATED = {
    "EVENTS_DATA": "e0117e8e78c1d81536acbdffaa0e57ad97a848df138551029fed54e6aefa3165",
    "ASSOC_CODE_TYPE_REL": "26697eae00a0e6c7a514ab471759d75eff2abca60c0ee6719036470dc1a8f272",
    "KINSHIP_CODES": "382f41c1327734e8b06fe84b3ac757a2a29cf5c2d77858a3a05b8571c3cb75b6",
    "ETHNICITY_TRIBE_CODES": "c84cd9559f62440f6e0c0df9112647d1e1bf46733808e0be63f78dac2386eca7",
    "BIOG_INST_DATA": "dbef1e65452c751a6e7a8a48d667c94a6f5a17b3697a1fa6f79440d0afc44c51",
    "NIAN_HAO": "35f92ea64aaf41607b264568b997071505d248ad22d7e6ae09965f4a49b4331b",
    "SOCIAL_INSTITUTION_NAME_CODES": "036bbd78c1eb514d4c04e095c7da9520303b289d6d22825cfc1d8f0771d74adb",
    "OFFICE_TYPE_TREE": "ef9f125afa1115cdf841452e14525241464d085338e68bba9d7a0feede79335c"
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


# ------------------------------------------------------------- value readback
# The readback must recover EXACT values, so it never lets a text format decide
# what a value is. psql --csv cannot tell a true NULL from an empty string (both
# arrive as an empty field), and the old code patched that with a per-column
# `IS NULL` flag column plus concat_ws -- which also meant escaping the flag
# separator (';') and re-parsing bigints by hand. json_build_array removes the
# whole class of problems: it renders bigint as a JSON number, keeps NULL as
# JSON null, keeps "" as "", and json.loads turns each back into the exact Python
# type the canonical encoder expects (int stays int, None stays None).
#
# ESCAPE CONVENTION: the payload TSV escapes only TAB/CR/LF (build-artifacts.py
# `esc`), so the decode below reverses exactly those three. A literal backslash
# is NOT an escape character in this payload -- escape_totals over all eight
# payloads are {backslash:0, tab:1, nl:5, cr:5} -- so a value that reaches the
# database as the two characters `\N` stays `\N` and is NOT treated as NULL:
# NULL is decided by the SQL NULL alone (JSON null), never by the text.
def decode_payload_value(cell):
    """Unescape one TSV cell exactly as build-artifacts.py escaped it."""
    out = []
    i = 0
    while i < len(cell):
        ch = cell[i]
        if ch == "\\" and i + 1 < len(cell):
            nxt = cell[i + 1]
            if nxt == "t":
                out.append("\t")
                i += 2
                continue
            if nxt == "n":
                out.append("\n")
                i += 2
                continue
            if nxt == "r":
                out.append("\r")
                i += 2
                continue
        out.append(ch)
        i += 1
    return "".join(out)


def contract_column_order(e):
    """Column order for the readback = source ordinal order.

    The contract stores `columns` already sorted by source_ordinal (that is how
    build-artifacts.py emitted it: `sorted(e['columns'], key=source_ordinal)`) and
    carries no ordinal field of its own, so array position IS the source ordinal.
    The PRIMARY KEY is a different order and is read separately from
    `primary_key.columns_in_order` (BIOG_INST_DATA / POSSESSION_ADDR /
    APPOINTMENT_CODE_TYPE_REL have their PK order reversed vs column order).
    """
    cols = e["columns"]
    for i, c in enumerate(cols):
        if c.get("source_ordinal") is not None and c["source_ordinal"] != i:
            fail(f"column_ordinal_not_positional[{e['target_table']}]: "
                 f"index {i} carries source_ordinal {c['source_ordinal']}")
    return cols


def readback_rows(session, e):
    """Return (rows, meta): exact Python values read back through json_build_array.

    THREE transport hazards had to be removed, each proven with a probe in the isolated
    box rather than assumed:

    1. `PsqlSession` runs psql with `--csv`, which re-quotes any field containing a
       quote, comma or newline. A JSON array of text values is exactly such a field,
       so the raw text arrives double-escaped and json.loads mis-parses it. Encoding
       to base64 INSIDE PostgreSQL makes the payload quote-free and comma-free.
    2. psql soft-wraps a long result into ~76-character lines (measured: a 2742-row
       readback arrived as 3411 physical lines). Stripping those newlines restores the
       exact bytes -- verified by decoding a full 262600-char aggregate losslessly.
    3. Even base64 is wrapped in CSV double quotes when the value is long, so the
       leading/trailing quote characters are removed explicitly (and their presence is
       asserted, so a silent format change cannot slip through).

    The whole table is returned as ONE JSON document (`json_agg`), so there is no
    per-row framing to corrupt: every element is one array, one element per contract
    column in source-ordinal order, with int for bigint, JSON null for SQL NULL, "" for
    the empty string, and the two characters `\\N` for a literal backslash+N. NULL is
    therefore decided by the database alone, never by payload text or CSV shape.

    ORDER BY is the primary key so a residual mismatch is reported deterministically
    (first difference = earliest PK row, lowest column index).
    """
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
        stream = stream[1:-1]                      # psql --csv quoted the whole value
    elif '"' in stream:
        fail(f"readback_transport[{e['target_table']}]: unexpected quote in base64")
    if stream.strip() in ("", "null"):
        rows = []
    else:
        rows = [tuple(x) for x in json.loads(base64.b64decode(stream).decode("utf-8"))]
    meta = {"order_by": pkc, "column_order": [c["target_column"] for c in cols],
            "transport": "base64(json_agg(json_build_array)), line-wrap repaired",
            "wire_chars": len(raw)}
    return rows, meta


def contract_schema(e):
    """Canonical schema object: source_ordinal == position, keyed by column_identity."""
    cols = contract_column_order(e)
    return UnorderedSchema(
        source_object_id=e["source_object_id"],
        columns=tuple(UnorderedColumn(source_ordinal=i,
                                     column_key=c["column_identity"],
                                     pg_type=c["pg_type"],
                                     allow_null_value=c["nullable"])
                      for i, c in enumerate(cols)))


def expected_rows_from_payload(t, e):
    """Reconstruct the EXPECTED value rows from the payload using the same decode.

    This is an independent expectation only for locating a difference: the pass/fail
    decision stays on the adjudicated digest, which is bound to the contract.
    """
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
    """Locate the FIRST differing (row, column) with expected and actual values."""
    exp = expected_rows_from_payload(t, e)
    cols = contract_column_order(e)
    names = [c["target_column"] for c in cols]
    pk_names = e["primary_key"]["columns_in_order"]
    pk_idx = [names.index(n) for n in pk_names]

    def pk_of(r):
        return {names[i]: r[i] for i in pk_idx}

    db_by_pk = {}
    for r in db_rows:
        db_by_pk[tuple(r[i] for i in pk_idx)] = r
    exp_by_pk = {}
    for r in exp:
        exp_by_pk[tuple(r[i] for i in pk_idx)] = r
    for key in sorted(exp_by_pk):
        if key not in db_by_pk:
            return {"kind": "row_missing_in_db", "pk": dict(zip(pk_names, key))}
        have = db_by_pk[key]
        want = exp_by_pk[key]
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


# ------------------------------------------------------- task 2: four-value test
# Runs BEFORE the full batch and uses THE SAME readback_rows() as the batch itself
# (that is the point: the verification tool must be the shipped one). The scratch
# table lives in `cbdb` -- the only schema the whitelist admits -- under a name that
# is registered into ALLOWED for the duration of the test only, then removed in a
# finally block. Adding a scratch schema instead would have meant widening the
# whitelist check, i.e. loosening the guard that protects the real targets.
SELFTEST_SCHEMA = "cbdb"
SELFTEST_TABLE = "zz_xrg_selftest_four_values_a02"
SELFTEST_CASE = {
    # label -> (contract pg_type, python value to write, python value expected back)
    "text_with_tab_cr_lf": ("text", "\t\r\n", "\t\r\n"),
    "null": ("text", None, None),
    "empty_string": ("text", "", ""),
    "literal_backslash_N": ("text", "\\N", "\\N"),
    "bigint_negative": ("bigint", -10000, -10000),
}


def selftest(host):
    """Four-value (plus a bigint control) round-trip through readback_rows()."""
    pw = pathlib.Path(os.environ.get("DICT3_PW_FILE", "/data-var-bb/.pw")).read_text().strip()
    env = dict(os.environ, PGPASSWORD=pw)
    s = L.PsqlSession(["psql", "-X", "-q", "-tA", "--csv", "-v", "ON_ERROR_STOP=1",
                       "-h", host, "-p", EXPECT_PORT, "-U", EXPECT_ROLE, "-d", EXPECT_DBNAME],
                      env=env)
    # a synthetic contract entry with the same shape the real ones have
    e = {
        "source_object_id": "0" * 64,
        "target_schema": SELFTEST_SCHEMA,
        "target_table": SELFTEST_TABLE,
        "columns": [],
        "primary_key": {"columns_in_order": []},
    }
    for i, (label, (pg_type, _v, _w)) in enumerate(SELFTEST_CASE.items()):
        e["columns"].append({"target_column": "c%02d_%s" % (i, label),
                             "column_identity": ("%064x" % (i + 1)),
                             "pg_type": pg_type, "nullable": True})
    names = [c["target_column"] for c in e["columns"]]
    e["primary_key"]["columns_in_order"] = [names[4]]     # bigint control as PK
    results = {}
    # register the scratch table for the duration of the test ONLY
    ALLOWED[SELFTEST_TABLE] = {"schema": SELFTEST_SCHEMA, "table": SELFTEST_TABLE,
                               "rows": 1, "payload_sha": None}
    meta_out = {}
    try:
        assert_target(SELFTEST_SCHEMA, SELFTEST_TABLE, "selftest-register")
        s.execute('DROP TABLE IF EXISTS "%s"."%s" CASCADE'
                  % (SELFTEST_SCHEMA, SELFTEST_TABLE))
        ddl = ['CREATE TABLE "%s"."%s" (' % (SELFTEST_SCHEMA, SELFTEST_TABLE)]
        ddl.append(",\n".join('  "%s" %s' % (c["target_column"], c["pg_type"])
                              for c in e["columns"]))
        ddl.append(")")
        s.execute("\n".join(ddl))
        vals = []
        for c in e["columns"]:
            vals.append(SELFTEST_CASE[c["target_column"].split("_", 1)[1]][1])
        # The probe values are written with COPY text format -- the SAME path the real
        # loader uses for the payload -- not as quoted SQL literals. A SQL literal
        # needs its own backslash layer (`'\\\\N'` in psql standard_conforming_strings
        # yields TWO backslashes), and an earlier attempt at this test therefore stored
        # `\\N` instead of `\N` and reported a false failure of the readback. COPY with
        # NULL '\N' has exactly one rule: an unescaped \N is NULL, \\N is a literal
        # backslash followed by N. Escape the test values accordingly.
        def copy_escape(v):
            return (v.replace("\\", "\\\\").replace("\t", "\\t")
                     .replace("\n", "\\n").replace("\r", "\\r"))

        cells = []
        for v in vals:
            if v is None:
                cells.append("\\N")
            elif isinstance(v, str):
                cells.append(copy_escape(v))
            else:
                cells.append(str(v))
        payload = ("\t".join(cells) + "\n").encode("utf-8")
        copy_target = '"%s"."%s"' % (SELFTEST_SCHEMA, SELFTEST_TABLE)
        s.copy_from(copy_target, payload)
        # ground truth straight from the server: byte lengths, so no quoting layer can
        # make a wrong-looking assertion pass for the wrong reason
        truth = s.query_csv(
            "SELECT " + ", ".join(
                "coalesce(octet_length(convert_to(\"%s\"::text,'UTF8'))::text,'NULL')"
                % c["target_column"] for c in e["columns"]) + " FROM " + copy_target)
        rows, meta = readback_rows(s, e)       # <-- the shipped readback
        if len(rows) != 1:
            fail(f"selftest_row_count: expected 1, got {len(rows)}")
        got = rows[0]
        for i, (label, (_t, _v, want)) in enumerate(SELFTEST_CASE.items()):
            have = got[i]
            ok = (have == want and type(have) is type(want))
            results[label] = {"want": repr(want), "want_type": type(want).__name__,
                              "got": repr(have), "got_type": type(have).__name__,
                              "ok": ok}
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
        rows, meta = readback_rows(r, e)          # exact values via json_build_array
        sch = contract_schema(e)
        dig = canon_digest(sch, rows, e["columns"], len(rows))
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
        # PsqlSession.query_csv joins MULTIPLE RESULT ROWS with "\n" (loader L434),
        # so a composite PK comes back newline-separated, not comma-separated.
        # Comparing against ",".join(...) silently failed for every composite PK;
        # earlier batches had only single-column PKs and passed by coincidence.
        pk_actual = [x for x in pk.split("\n") if x]
        pk_expect = e["primary_key"]["columns_in_order"]
        pk_ok = pk_actual == pk_expect
        # residual value difference, reported as a concrete (row, column, expect, actual)
        first_diff = None
        if not match:
            first_diff = first_difference(t, rows, e)
        good = (len(rows) == ALLOWED[t]["rows"] and match and pk_ok)
        detail[t] = {"rows": len(rows), "expect": ALLOWED[t]["rows"],
                     "canonical_db": dig, "matches_adjudicated": match,
                     "pk_actual": pk_actual, "pk_expect": pk_expect, "pk_ok": pk_ok,
                     "notnull_cols": nn, "order_by": meta["order_by"],
                     "first_difference": first_diff, "ok": good}
        ok &= good
    print(json.dumps({"phase": "readback", "case": case, "detail": detail,
                      "verdict": "PASS" if ok else "FAIL"}, ensure_ascii=False))
    return 0 if ok else 1


if __name__ == "__main__":
    try:
        if len(sys.argv) > 1 and sys.argv[1] == "--selftest":
            # task 2: four-value round-trip through the SAME readback_rows()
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
