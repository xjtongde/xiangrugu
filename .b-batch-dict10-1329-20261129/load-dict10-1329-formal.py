#!/usr/bin/env python3
"""PRODUCTION entry: load the three CBDB dictionary tables into pg32b:5433/xiangrugu.

PHYSICALLY SEPARATE from the isolation harness (load-dict3.py). Deliberately:

  * NO host / dbname / port argument -- the endpoint is hardcoded below and there is no
    CLI surface that can move it. A wrong-instance run is structurally impossible to
    request, not merely discouraged by documentation.
  * NO rollback / fail-after / corrupt / dry-run-injection switch. The only mode flag is
    --preflight-only, which stops BEFORE any DDL and performs no writes; it cannot be
    used to "test a rollback" against production because it never reaches the write path.
  * Does NOT import load-dict3.py, so none of the isolation injection logic is on this
    execution path.

Pre-flight runs INSIDE THE SAME SESSION that will execute the DDL -- a check performed on
a different connection proves nothing about the one that writes. Any mismatch aborts with
a non-zero exit before a single statement is sent.
"""
import argparse
import hashlib
import json
import pathlib
import sys

sys.path.insert(0, "/app/datamgmt/src")
from xiangrugu_datamgmt import cbdb_social_addr_loader as L  # noqa: E402
from xiangrugu_datamgmt.unordered_values import (  # noqa: E402
    UnorderedSchema, UnorderedColumn, UnorderedLimits,
    header_bytes, trailer_bytes, encode_unordered_row)

# ------------------------------------------------------------------ fixed endpoint
# Hardcoded on purpose: the formal entry must not accept an arbitrary instance.
CONNECT_HOST = "pg32b"
CONNECT_PORT = 5433          # host-32 published port for the target instance
IN_SESSION_PORT = "5432"     # what SHOW port must report inside the session
DBNAME = "xiangrugu"
LOAD_ROLE = "xrg_loader"
INSTANCE_MARKER = "3d93fc7741f66f1f01aa250b25c4959addfe4c84df22ecbd0d0f82c13920c1fc"

ART_DIR = pathlib.Path("/data/var/b-batch/dict10-1329")
CONTRACT = ART_DIR / "contract-ten-tables.json"
CONTRACT_SHA = "ab93b0ff395a965810d3f89ae0429e3f041b1cbeb39b8228dc6a755fb7af155f"

ALLOWED = {
    "OFFICE_CATEGORIES": [
        "cbdb",
        "cbdb__office_u5f_categories",
        15,
        "d109db86e0c6b32a841f600833f6783ed865386b8b78b9dda3bacfb933930810"
    ],
    "POSSESSION_DATA": [
        "cbdb",
        "cbdb__possession_u5f_data",
        60,
        "740d4066612e099f5335e820a3d1c0df404d6c6cf68c58ae6e27265181e15566"
    ],
    "POSSESSION_ADDR": [
        "cbdb",
        "cbdb__possession_u5f_addr",
        62,
        "92cb215a6a0c93960f0f1b3194dc658c18351bd9b9e9e4542c69fe83ad0f32e7"
    ],
    "DYNASTIES": [
        "cbdb",
        "cbdb__dynasties",
        85,
        "dacf57f54f63bfda65dd0778b54a7b7282bb8017abefaa72fe299156529a216d"
    ],
    "APPOINTMENT_CODE_TYPE_REL": [
        "cbdb",
        "cbdb__appointment_u5f_code_u5f_type_u5f_rel",
        109,
        "4f5a33f5792fe129de4426441fbccab1497016eb40a268c0d6d0ae6b960e2887"
    ],
    "TEXT_TYPE": [
        "cbdb",
        "cbdb__text_u5f_type",
        126,
        "42624d160418035789b9a82c6d4edee73472fa33de70358ff04504d0838caa53"
    ],
    "TEXT_BIBLCAT_CODE_TYPE_REL": [
        "cbdb",
        "cbdb__text_u5f_biblcat_u5f_code_u5f_type_u5f_rel",
        144,
        "af936164544a0b316f2736c5443e9a7867d5e84037c8f9492fb75c7d8427f9ce"
    ],
    "KIN_MOURNING_STEPS": [
        "cbdb",
        "cbdb__kin_u5f_mourning_u5f_steps",
        159,
        "80af6946f49a9db23f33ad0320d05e16d87064dc0ac2e530ab12a49e861ed9e7"
    ],
    "ENTRY_CODE_TYPE_REL": [
        "cbdb",
        "cbdb__entry_u5f_code_u5f_type_u5f_rel",
        284,
        "2944e1e00d9bf6a8fa6ae966988bd4ed0ec0a1349f616cdc92b7a386bc2b4992"
    ],
    "STATUS_CODE_TYPE_REL": [
        "cbdb",
        "cbdb__status_u5f_code_u5f_type_u5f_rel",
        285,
        "52189ed1bd45bf6a9c837e3c07376db0d385a712d78e630714f8c04c84590ac8"
    ]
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


class Refused(Exception):
    def __init__(self, code, detail=""):
        self.code, self.detail = code, detail
        super().__init__(code)


def assert_target(schema, table, ctx):
    if schema != "cbdb":
        raise Refused(f"whitelist_violation[{ctx}]", f"schema {schema!r} != 'cbdb'")
    if table not in {v[1] for v in ALLOWED.values()}:
        raise Refused(f"whitelist_violation[{ctx}]", f"table {table!r} not allowlisted")
    if not all(c.isalnum() or c == "_" for c in table):
        raise Refused(f"identifier_check[{ctx}]", f"unsafe identifier {table!r}")


def qrel(schema, table, ctx):
    assert_target(schema, table, ctx)
    return f'"{schema}"."{table}"'


def ddl_for_target(e):
    defs = ['  "%s" %s%s' % (c["target_column"], c["pg_type"],
                             "" if c["nullable"] else " NOT NULL") for c in e["columns"]]
    defs.append("  PRIMARY KEY (%s)" % ", ".join(
        '"%s"' % c for c in e["primary_key"]["columns_in_order"]))
    sql = "CREATE TABLE %s (\n" % qrel(e["target_schema"], e["target_table"], "ddl") \
        + ",\n".join(defs) + "\n);"
    if "CREATE SCHEMA" in sql.upper():
        raise Refused("schema_creation_forbidden", "built DDL contains CREATE SCHEMA")
    return sql


def canon(sch, rows, n):
    lim = UnorderedLimits()
    h = hashlib.sha256()
    h.update(header_bytes(sch))
    for f in sorted(encode_unordered_row(sch, tuple(r), limits=lim) for r in rows):
        h.update(f)
    h.update(trailer_bytes(n))
    return h.hexdigest()


def column_schema(e):
    cols = tuple(UnorderedColumn(source_ordinal=i, column_key=c["column_identity"],
                                 pg_type=c["pg_type"], allow_null_value=c["nullable"])
                 for i, c in enumerate(e["columns"]))
    return UnorderedSchema(source_object_id=e["source_object_id"], columns=cols)


def preflight(session, art):
    """Six checks, executed IN THIS SESSION, before any DDL."""
    obs = {}
    db = session.query_csv("SELECT current_database()").strip()
    obs["current_database"] = db
    if db != DBNAME:
        raise Refused("target_database_mismatch", db)

    port = session.query_csv("SHOW port").strip()
    obs["in_session_port"] = port
    if port != IN_SESSION_PORT:
        raise Refused("in_session_port_mismatch", port)

    su = session.query_csv("SELECT session_user").strip()
    cu = session.query_csv("SELECT current_user").strip()
    obs["session_user"], obs["current_user"] = su, cu
    if su != LOAD_ROLE or cu != LOAD_ROLE:
        raise Refused("role_mismatch", f"session_user={su} current_user={cu}")

    sup = session.query_csv(
        "SELECT rolsuper::int FROM pg_roles WHERE rolname = current_user").strip()
    obs["superuser_flag"] = sup
    if sup != "0":
        raise Refused("role_is_superuser", sup)

    mk = session.query_csv(
        "SELECT count(*) FROM public.xrg_instance_marker").strip()
    obs["marker_rows"] = int(mk)
    if mk != "1":
        raise Refused("instance_marker_not_exactly_one_row", mk)
    val = session.query_csv(
        "SELECT instance_id FROM public.xrg_instance_marker").strip()
    obs["instance_marker"] = val
    if val != INSTANCE_MARKER:
        raise Refused("instance_marker_mismatch", val)

    for t in ORDER:
        sch, tb = art[t]["target_schema"], art[t]["target_table"]
        reg = session.query_csv("SELECT coalesce(to_regclass('%s.%s')::text,'ABSENT')"
                                % (sch, tb)).strip()
        obs[f"absent:{tb}"] = reg
        if "ABSENT" not in reg:
            raise Refused("target_already_present", f"{t}: {reg}")
    return obs


def main():
    ap = argparse.ArgumentParser(description="Formal three-table dictionary loader")
    # ONLY this flag. No --host/--dbname/--port/--rollback/--fail-after by design.
    ap.add_argument("--preflight-only", action="store_true",
                    help="run the six pre-flight checks then stop BEFORE any DDL (no writes)")
    args = ap.parse_args()

    pw = pathlib.Path("/secrets/xrg_loader_password").read_text().strip()
    import os
    env = dict(os.environ, PGPASSWORD=pw)

    raw = CONTRACT.read_bytes()
    got = hashlib.sha256(raw).hexdigest()
    if got != CONTRACT_SHA:
        print(json.dumps({"outcome": "REFUSED", "error_code": "contract_digest_mismatch",
                          "detail": got}, ensure_ascii=False))
        return 2
    art = json.loads(raw)["tables"]
    if sorted(art) != sorted(ALLOWED):
        print(json.dumps({"outcome": "REFUSED", "error_code": "contract_table_set_mismatch"},
                         ensure_ascii=False))
        return 2

    # payload digests over the ACTUAL bytes we are about to feed to COPY
    blobs = {}
    for t in ORDER:
        b = (ART_DIR / f"{t}.payload.tsv").read_bytes()
        d = hashlib.sha256(b).hexdigest()
        if d != ALLOWED[t][3]:
            print(json.dumps({"outcome": "REFUSED",
                              "error_code": f"payload_digest_mismatch:{t}",
                              "detail": d}, ensure_ascii=False))
            return 2
        if len(b.decode().splitlines()) != ALLOWED[t][2]:
            print(json.dumps({"outcome": "REFUSED",
                              "error_code": f"payload_line_count_mismatch:{t}"},
                             ensure_ascii=False))
            return 2
        blobs[t] = b

    session = L.PsqlSession(["psql", "-X", "-q", "-tA", "--csv", "-v", "ON_ERROR_STOP=1",
                             "-h", CONNECT_HOST, "-p", str(CONNECT_PORT),
                             "-U", LOAD_ROLE, "-d", DBNAME], env=env)
    try:
        obs = preflight(session, art)
    except Refused as r:
        print(json.dumps({"outcome": "REFUSED_BEFORE_ANY_DDL", "error_code": r.code,
                          "detail": r.detail, "observed": obs if 'obs' in dir() else None},
                         ensure_ascii=False))
        return 2

    print(json.dumps({"phase": "preflight", "outcome": "PASSED", "observed": obs,
                      "endpoint": {"connect_host": CONNECT_HOST, "connect_port": CONNECT_PORT,
                                   "dbname": DBNAME, "role": LOAD_ROLE}},
                     ensure_ascii=False))

    if args.preflight_only:
        print(json.dumps({"phase": "stop", "mode": "preflight_only",
                          "writes_performed": False, "outcome": "NO_WRITE_PREFLIGHT_OK"},
                         ensure_ascii=False))
        return 0

    sent = []
    session.begin()
    try:
        for t in ORDER:
            sql = ddl_for_target(art[t])
            sent.append(sql)
            session.execute(sql)
            session.copy_from(qrel(art[t]["target_schema"], art[t]["target_table"], "copy"),
                              blobs[t])
        counts = {}
        for t in ORDER:
            n = int(session.query_csv("SELECT count(*) FROM %s" % qrel(
                art[t]["target_schema"], art[t]["target_table"], "count")).strip())
            counts[t] = n
            if n != ALLOWED[t][2]:
                raise Refused(f"row_count_mismatch:{t}", str(n))
        session.commit()
        print(json.dumps({"phase": "load", "outcome": "COMMITTED",
                          "pre_commit_counts": counts, "statements_sent": len(sent),
                          "create_schema_emitted": any("CREATE SCHEMA" in s.upper() for s in sent)},
                         ensure_ascii=False))
        return 0
    except Exception as ex:                       # noqa: BLE001
        session.rollback()
        print(json.dumps({"phase": "load", "outcome": "ROLLED_BACK",
                          "error": str(ex)[:200]}, ensure_ascii=False))
        return 2


if __name__ == "__main__":
    sys.exit(main())
