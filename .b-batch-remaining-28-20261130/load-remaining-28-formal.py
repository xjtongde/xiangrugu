#!/usr/bin/env python3
"""PRODUCTION entry: load the 28 REMAINING CBDB tables into pg32b:5433/xiangrugu.

This is the entry that closes release-package gap G1 ("no 28-table formal loader").
It reuses the skeleton proven by load-dict10-1283-formal.py -- hardcoded endpoint,
six in-session pre-flight checks, one explicit transaction, --preflight-only -- and
changes only what the 28-table batch requires: the artifact directory, the contract
digest, and the 28-entry table allowlist.

Deliberately:
  * NO host / dbname / port argument. The endpoint is hardcoded below and there is no
    CLI surface that can move it. A wrong-instance run cannot be requested, not merely
    discouraged by documentation.
  * NO rollback / fail-after / corrupt / dry-run-injection switch. The only mode flag is
    --preflight-only, which stops BEFORE any DDL and performs no writes.
  * Artifacts are verified from the RAW BYTES actually about to be fed to COPY. A
    contract or payload that does not match its recorded digest aborts with exit 2 and
    no statement is ever sent.

CREDENTIALS (release-package gap G2). The password is read from the IN-CONTAINER path
/secrets/xrg_loader_password, which is FIXED BY THIS ENTRY. The HOST-side file is
/opt/mydocker/xiangrugu/secrets/xrg_loader_password (mode 400); the historic
/run/secrets/ path no longer exists on the host (it was a tmpfs that did not survive a
reboot), so the host path MUST be supplied via --mount and the mount target MUST be
/secrets/xrg_loader_password. The value is never printed and never placed on argv.

TIMEOUTS (release-package gap G3). pg32b runs with statement_timeout=0, lock_timeout=0
and idle_in_transaction_session_timeout=0. This batch holds one transaction across
5,533,752 rows, so all three are set with SET LOCAL immediately after BEGIN -- inside
the transaction, before the first DDL, and scoped to this transaction only so the
instance defaults are left untouched. Values come from a measured a full 28-table load
on an isolated instance: total wall 23.280s, slowest single COPY 4.797s (BIOG_MAIN).
statement_timeout applies per STATEMENT, not per transaction, so 60s is ~12.5x the
slowest COPY and does not cut off the 23s batch.
"""
import argparse
import hashlib
import json
import pathlib
import sys

sys.path.insert(0, "/app/datamgmt/src")
from xiangrugu_datamgmt import cbdb_social_addr_loader as L  # noqa: E402

# ------------------------------------------------------------------ fixed endpoint
# Hardcoded on purpose: the formal entry must not accept an arbitrary instance.
CONNECT_HOST = "pg32b"
CONNECT_PORT = 5433          # host-32 published port for the target instance
IN_SESSION_PORT = "5432"     # what SHOW port must report inside the session
DBNAME = "xiangrugu"
LOAD_ROLE = "xrg_loader"
LOAD_SCHEMA = "cbdb"
INSTANCE_MARKER = "3d93fc7741f66f1f01aa250b25c4959addfe4c84df22ecbd0d0f82c13920c1fc"
PW_PATH = "/secrets/xrg_loader_password"

# ------------------------------------------------------------------ fixed artifacts
ART_DIR = pathlib.Path("/data/var/b-batch/remaining-28")
CONTRACT = ART_DIR / "contract-remaining-28.json"
CONTRACT_SHA = "bd83f74b8cc907a4b672ced38cfce91addd87b3038a195e92fb21cf5472a26b9"
CONTRACT_TABLES = 28
EXPECTED_TOTAL_ROWS = 5533752

# ------------------------------------------------------------------ timeouts (SET LOCAL)
LOCK_TIMEOUT_MS = 5000                     # fail fast on a conflicting lock
STATEMENT_TIMEOUT_MS = 60000               # per statement; slowest COPY measured 4.797s
IDLE_IN_TXN_TIMEOUT_MS = 60000             # whole batch measured 23.280s

# ------------------------------------------------------------------ table allowlist
# (target_schema, target_table, expected_rows, payload_sha256) -- exactly 28 entries.
# Keyed by SOURCE table name, which is also the contract's `tables` key and the
# payload filename stem.
ALLOWED = {
    "ADDR_BELONGS_DATA": (
        "cbdb", "cbdb__addr_u5f_belongs_u5f_data", 37177,
        "b67176daf5d9d1ddc80feda6a7ac6352d344dccbdb46ae734846c8e4720dbb24"),
    "ADMIN_CAT_CODE_TYPE_REL": (
        "cbdb", "cbdb__admin_u5f_cat_u5f_code_u5f_type_u5f_rel", 0,
        "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"),
    "ADMIN_CAT_TYPES": (
        "cbdb", "cbdb__admin_u5f_cat_u5f_types", 0,
        "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"),
    "ALTNAME_DATA": (
        "cbdb", "cbdb__altname_u5f_data", 208828,
        "afbd423ed473d5565bdf3beefae93431c705030073e5bd0dfb85c5a0b9e50b6d"),
    "ASSOC_CODES": (
        "cbdb", "cbdb__assoc_u5f_codes", 498,
        "d12488f6cd00a62660f0c70447178b30e985776af31221c80432b0879d28e74c"),
    "ASSOC_DATA": (
        "cbdb", "cbdb__assoc_u5f_data", 190048,
        "9b31a905b094a5b5017ac309c1dfd16496ea200a18f68710aa545c3fb8e01362"),
    "BIOG_ADDR_DATA": (
        "cbdb", "cbdb__biog_u5f_addr_u5f_data", 461637,
        "d3b1111f07e6e4e89bb6f35232066f750189f872ddb84a61e5450f0c8ea6ec13"),
    "BIOG_MAIN": (
        "cbdb", "cbdb__biog_u5f_main", 661969,
        "93bdec2aba2420bb740cc3a745dcd033cfdf8c46baf7bab8f9486c51eda1ddc3"),
    "BIOG_SOURCE_DATA": (
        "cbdb", "cbdb__biog_u5f_source_u5f_data", 1254135,
        "cdbecc7eaa16dde3a88de2a037494e89b4e14507738c62ee7d93353329b2e4c8"),
    "BIOG_TEXT_DATA": (
        "cbdb", "cbdb__biog_u5f_text_u5f_data", 53354,
        "020c55d7a0f27391d7b5c3ffc253bbfd08b241aaa2b3caa4f7107fa11d76da81"),
    "ENTRY_DATA": (
        "cbdb", "cbdb__entry_u5f_data", 264975,
        "965be959e77787884df30496c81aa6463d8dfb6dd6eb8e57289962c81cc00793"),
    "EVENTS_ADDR": (
        "cbdb", "cbdb__events_u5f_addr", 4,
        "b5514c5ae66b05c6a0019488b4ad916286ac2d0b51beed2002aa84bf56947be5"),
    "EVENT_CODES": (
        "cbdb", "cbdb__event_u5f_codes", 117,
        "37b5a2185276262593ed074dcb549992cb7c6a5d01690c4824a7f09823a9b654"),
    "KINREL_REDUCTION": (
        "cbdb", "cbdb__kinrel_u5f_reduction", 8,
        "ce04407313bac03d93576b49ef5892e5bcfaf728a47d9dadfcf197ed2bd54a6d"),
    "KIN_DATA": (
        "cbdb", "cbdb__kin_u5f_data", 562711,
        "974f7445a15aa2e17142fd9e80b4f5f0c9ca98ce1f8b33c0532373930cde3c1e"),
    "KIN_MOURNING": (
        "cbdb", "cbdb__kin_u5f_mourning", 159,
        "6f51c4018ae8b81f5f4bba4d1373fc00e5615a418bb0ccd84dfb65b1b11507e5"),
    "MERGED_PERSON_DATA": (
        "cbdb", "cbdb__merged_u5f_person_u5f_data", 5994,
        "c811b3a2042d5c263f259b7711a3d4b7646d817e24991e3c6d9152001bd2ff6d"),
    "OFFICE_CODE_TYPE_REL": (
        "cbdb", "cbdb__office_u5f_code_u5f_type_u5f_rel", 43783,
        "27e6b89f5dd613da85516dc632a7b19a1a622b70f527b1ecfc20e20ba692c079"),
    "POSTED_TO_ADDR_DATA": (
        "cbdb", "cbdb__posted_u5f_to_u5f_addr_u5f_data", 465284,
        "07762117dd9f9af65f902cd98a0cff617df3f220bbc6c947d492210a621f19e8"),
    "POSTED_TO_OFFICE_DATA": (
        "cbdb", "cbdb__posted_u5f_to_u5f_office_u5f_data", 591518,
        "cb9cde477f38bf99eefbd6f3a201ab8fbbb0d5fc97f0d21c27097e40dd3e61fe"),
    "POSTING_DATA": (
        "cbdb", "cbdb__posting_u5f_data", 591487,
        "3c2bbf6213b84f4a32b6378a505e265a3ed85263b908c22e0bc727e13ee5faff"),
    "SOCIAL_INSTITUTION_ADDR_TYPES": (
        "cbdb", "cbdb__social_u5f_institution_u5f_addr_u5f_types", 2,
        "7b1c936cd227d0796a2569f8177e3a38f61a8cd2821d879148f9107836ad11b9"),
    "SOCIAL_INSTITUTION_ALTNAME_CODES": (
        "cbdb", "cbdb__social_u5f_institution_u5f_altname_u5f_codes", 1,
        "5bf7e7e4dc6d9b92463a9943f50ffac4b720375911e15389699750a1e5168a43"),
    "SOCIAL_INSTITUTION_ALTNAME_DATA": (
        "cbdb", "cbdb__social_u5f_institution_u5f_altname_u5f_data", 0,
        "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"),
    "SOCIAL_INSTITUTION_CODES": (
        "cbdb", "cbdb__social_u5f_institution_u5f_codes", 4012,
        "012dc6234ac7de9b7d05b9e8e676034083c2d2adf81ad05563125a8d91462b4e"),
    "STATUS_DATA": (
        "cbdb", "cbdb__status_u5f_data", 73530,
        "759d5a74ae571403594e29c772f91764db39c08e0efa476f9134a551347fdc91"),
    "TEXT_BIBLCAT_CODES": (
        "cbdb", "cbdb__text_u5f_biblcat_u5f_codes", 144,
        "55dfcb607bddea7984fee84d9d7542a83d1d2edb89b92b872ed54bdfd00d5aa8"),
    "TEXT_CODES": (
        "cbdb", "cbdb__text_u5f_codes", 62377,
        "d479b14c0d717225dfe5ad1a88dbc5a45714ccf9766340c0564614c7ae12de6b"),
}

# Deterministic load order: alphabetical by source table name. Order does not affect
# correctness (no cross-table foreign keys are created), it only makes runs matchable.
ORDER = sorted(ALLOWED)

# The two source tables that declare no primary key. Their DDL omits the PRIMARY KEY
# clause entirely -- emitting "PRIMARY KEY ()" is a syntax error.
NO_PK = frozenset({"SOCIAL_INSTITUTION_ALTNAME_CODES",
                   "SOCIAL_INSTITUTION_ALTNAME_DATA"})


class Refused(Exception):
    def __init__(self, code, detail=""):
        self.code, self.detail = code, detail
        super().__init__(code)


def emit(obj):
    print(json.dumps(obj, ensure_ascii=False))


def _pg_ms(ms):
    """Render a millisecond count the way PostgreSQL's GUC output does.

    current_setting('lock_timeout') returns e.g. '5s' or '1min', not '5000'.
    """
    if ms % 60000 == 0:
        return "%dmin" % (ms // 60000)
    if ms % 1000 == 0:
        return "%ds" % (ms // 1000)
    return "%dms" % ms


def assert_target(schema, table, ctx):
    if schema != LOAD_SCHEMA:
        raise Refused(f"whitelist_violation[{ctx}]", f"schema {schema!r} != {LOAD_SCHEMA!r}")
    if table not in {v[1] for v in ALLOWED.values()}:
        raise Refused(f"whitelist_violation[{ctx}]", f"table {table!r} not allowlisted")
    if not all(c.isalnum() or c == "_" for c in table):
        raise Refused(f"identifier_check[{ctx}]", f"unsafe identifier {table!r}")


def qrel(schema, table, ctx):
    assert_target(schema, table, ctx)
    return f'"{schema}"."{table}"'


def ddl_for_target(t, e):
    defs = ['  "%s" %s%s' % (c["target_column"], c["pg_type"],
                             "" if c["nullable"] else " NOT NULL") for c in e["columns"]]
    pk = e["primary_key"]["columns_in_order"]
    if pk:
        defs.append("  PRIMARY KEY (%s)" % ", ".join('"%s"' % c for c in pk))
    elif t not in NO_PK:
        raise Refused(f"unexpected_missing_pk:{t}", "not in the NO_PK set")
    sql = "CREATE TABLE %s (\n" % qrel(e["target_schema"], e["target_table"], "ddl") \
        + ",\n".join(defs) + "\n);"
    if "CREATE SCHEMA" in sql.upper():
        raise Refused("schema_creation_forbidden", "built DDL contains CREATE SCHEMA")
    return sql


def verify_artifacts():
    """Five checks over the RAW BYTES about to be fed to COPY. Any mismatch -> exit 2.

    Runs BEFORE a session is even opened, so a bad artifact can never reach the DB.
    Returns (art, blobs).
    """
    try:
        raw = CONTRACT.read_bytes()
    except OSError as ex:
        emit({"phase": "artifacts", "outcome": "REFUSED", "error_code": "contract_unreadable",
              "detail": str(ex)[:200]})
        raise SystemExit(2)

    # ---- 1. contract digest ------------------------------------------------
    got = hashlib.sha256(raw).hexdigest()
    if got != CONTRACT_SHA:
        emit({"phase": "artifacts", "outcome": "REFUSED",
              "error_code": "contract_digest_mismatch",
              "expected": CONTRACT_SHA, "actual": got})
        raise SystemExit(2)

    try:
        doc = json.loads(raw)
    except ValueError as ex:
        emit({"phase": "artifacts", "outcome": "REFUSED", "error_code": "contract_unparsable",
              "detail": str(ex)[:200]})
        raise SystemExit(2)

    art = doc.get("tables")
    if doc.get("batch") != "remaining-28" or not isinstance(art, dict):
        emit({"phase": "artifacts", "outcome": "REFUSED",
              "error_code": "contract_shape_mismatch", "batch": doc.get("batch")})
        raise SystemExit(2)

    # ---- 2. table set exactly equals the allowlist --------------------------
    if len(art) != CONTRACT_TABLES:
        emit({"phase": "artifacts", "outcome": "REFUSED",
              "error_code": "contract_table_count_mismatch",
              "expected": CONTRACT_TABLES, "actual": len(art)})
        raise SystemExit(2)
    if set(art) != set(ALLOWED):
        emit({"phase": "artifacts", "outcome": "REFUSED",
              "error_code": "contract_table_set_mismatch",
              "only_in_contract": sorted(set(art) - set(ALLOWED)),
              "only_in_entry": sorted(set(ALLOWED) - set(art))})
        raise SystemExit(2)

    # ---- 3/4. per-table payload digest and line count, 5. total rows --------
    blobs = {}
    total = 0
    for t in ORDER:
        e = art[t]
        sch, tb, rows, sha = ALLOWED[t]
        # the contract's own claim must match the entry's constant, else the entry and
        # the artifact disagree about what is being loaded
        if (e["target_schema"], e["target_table"], e["expected_rows"],
                e["payload_sha256"]) != (sch, tb, rows, sha):
            emit({"phase": "artifacts", "outcome": "REFUSED",
                  "error_code": f"contract_entry_disagrees_with_code:{t}",
                  "contract": [e["target_schema"], e["target_table"],
                               e["expected_rows"], e["payload_sha256"]],
                  "entry": [sch, tb, rows, sha]})
            raise SystemExit(2)

        p = ART_DIR / f"{t}.payload.tsv"
        try:
            b = p.read_bytes()
        except OSError as ex:
            emit({"phase": "artifacts", "outcome": "REFUSED",
                  "error_code": f"payload_unreadable:{t}", "detail": str(ex)[:200]})
            raise SystemExit(2)

        d = hashlib.sha256(b).hexdigest()
        if d != sha:
            emit({"phase": "artifacts", "outcome": "REFUSED",
                  "error_code": f"payload_digest_mismatch:{t}",
                  "expected": sha, "actual": d})
            raise SystemExit(2)

        n = b.count(b"\n")
        if n != rows:
            emit({"phase": "artifacts", "outcome": "REFUSED",
                  "error_code": f"payload_line_count_mismatch:{t}",
                  "expected": rows, "actual": n})
            raise SystemExit(2)

        blobs[t] = b
        total += rows

    if total != EXPECTED_TOTAL_ROWS:
        emit({"phase": "artifacts", "outcome": "REFUSED",
              "error_code": "total_rows_mismatch",
              "expected": EXPECTED_TOTAL_ROWS, "actual": total})
        raise SystemExit(2)

    return art, blobs, len(raw)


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

    mk = session.query_csv("SELECT count(*) FROM public.xrg_instance_marker").strip()
    obs["marker_rows"] = int(mk)
    if mk != "1":
        raise Refused("instance_marker_not_exactly_one_row", mk)
    val = session.query_csv("SELECT instance_id FROM public.xrg_instance_marker").strip()
    obs["instance_marker"] = val
    if val != INSTANCE_MARKER:
        raise Refused("instance_marker_mismatch", val)

    # every target table must be ABSENT -- recomputed inside the writing session
    present = []
    for t in ORDER:
        sch, tb = art[t]["target_schema"], art[t]["target_table"]
        reg = session.query_csv("SELECT coalesce(to_regclass('%s.%s')::text,'ABSENT')"
                                % (sch, tb)).strip()
        if reg != "ABSENT":
            present.append(f"{t}:{reg}")
    obs["targets_present"] = present
    if present:
        raise Refused("target_already_present", present[:5])
    return obs


def main():
    ap = argparse.ArgumentParser(description="Formal 28-table remaining-CBDB loader")
    # ONLY this flag. No --host/--dbname/--port/--rollback/--fail-after by design.
    ap.add_argument("--preflight-only", action="store_true",
                    help="verify artifacts + six pre-flight checks, then stop BEFORE "
                         "any DDL (no writes)")
    args = ap.parse_args()

    # ---- artifacts first: nothing touches the database if these are wrong ----
    art, blobs, contract_bytes = verify_artifacts()
    emit({"phase": "artifacts", "outcome": "VERIFIED",
          "contract_sha256": CONTRACT_SHA, "contract_bytes": contract_bytes,
          "tables": len(art), "total_rows": EXPECTED_TOTAL_ROWS})
    del blobs  # re-read at COPY time so the bytes checked are the bytes sent

    pw = pathlib.Path(PW_PATH).read_text().strip()
    import os
    env = dict(os.environ, PGPASSWORD=pw)

    session = L.PsqlSession(["psql", "-X", "-q", "-tA", "--csv", "-v", "ON_ERROR_STOP=1",
                             "-h", CONNECT_HOST, "-p", str(CONNECT_PORT),
                             "-U", LOAD_ROLE, "-d", DBNAME], env=env)
    obs = None
    try:
        obs = preflight(session, art)
    except Refused as r:
        emit({"outcome": "REFUSED_BEFORE_ANY_DDL", "error_code": r.code,
              "detail": r.detail, "observed": obs})
        return 2

    emit({"phase": "preflight", "outcome": "PASSED", "observed": obs,
          "endpoint": {"connect_host": CONNECT_HOST, "connect_port": CONNECT_PORT,
                       "dbname": DBNAME, "role": LOAD_ROLE}})

    if args.preflight_only:
        emit({"phase": "stop", "mode": "preflight_only",
              "writes_performed": False, "outcome": "NO_WRITE_PREFLIGHT_OK"})
        return 0

    sent = []
    session.begin()
    # ---- timeouts FIRST, inside the transaction, before any DDL --------------
    # SET LOCAL outside a transaction block only WARNs and still returns "SET", so a
    # misplaced or silently-dropped call would leave the timeouts at 0 with the program
    # believing they were applied. Hence: issue them here (BEGIN is above), then READ
    # THEM BACK and refuse if any did not take effect.
    session.execute("SET LOCAL lock_timeout = %d" % LOCK_TIMEOUT_MS)
    session.execute("SET LOCAL statement_timeout = %d" % STATEMENT_TIMEOUT_MS)
    session.execute("SET LOCAL idle_in_transaction_session_timeout = %d"
                    % IDLE_IN_TXN_TIMEOUT_MS)
    applied = session.query_csv(
        "SELECT current_setting('lock_timeout') || '|' || "
        "current_setting('statement_timeout') || '|' || "
        "current_setting('idle_in_transaction_session_timeout')").strip()
    got = applied.split("|")
    want = [_pg_ms(ms) for ms in (LOCK_TIMEOUT_MS, STATEMENT_TIMEOUT_MS,
                                  IDLE_IN_TXN_TIMEOUT_MS)]
    if got != want:
        session.rollback()
        emit({"phase": "timeouts", "outcome": "ROLLED_BACK",
              "error_code": "timeouts_not_applied",
              "expected": want, "actual": got, "statements_attempted": 0})
        return 2
    emit({"phase": "timeouts", "outcome": "APPLIED_INSIDE_TXN",
          "lock_timeout": got[0], "statement_timeout": got[1],
          "idle_in_transaction_session_timeout": got[2]})
    try:
        for t in ORDER:
            sql = ddl_for_target(t, art[t])
            sent.append(sql)
            session.execute(sql)
            b = (ART_DIR / f"{t}.payload.tsv").read_bytes()
            if hashlib.sha256(b).hexdigest() != ALLOWED[t][3]:
                raise Refused(f"payload_changed_during_run:{t}", "")
            # An EMPTY payload must not go through copy_from: that helper appends a
            # newline when the text does not end in one, turning a 0-byte payload into
            # a single blank line, which COPY reads as one row of empty strings
            # ("invalid input syntax for type bigint: \"\""). A table whose source has
            # zero rows gets zero data lines -- only the terminator.
            if b:
                session.copy_from(qrel(art[t]["target_schema"], art[t]["target_table"],
                                       "copy"), b)
            del b
        counts = {}
        for t in ORDER:
            n = int(session.query_csv("SELECT count(*) FROM %s" % qrel(
                art[t]["target_schema"], art[t]["target_table"], "count")).strip())
            counts[t] = n
            if n != ALLOWED[t][2]:
                raise Refused(f"row_count_mismatch:{t}", f"got {n}, want {ALLOWED[t][2]}")
        total = sum(counts.values())
        if total != EXPECTED_TOTAL_ROWS:
            raise Refused("total_rows_mismatch_after_load", str(total))
        session.commit()
        emit({"phase": "load", "outcome": "COMMITTED",
              "tables": len(counts), "total_rows": total,
              "per_table_counts": counts, "statements_sent": len(sent),
              "timeouts_ms": {"lock_timeout": LOCK_TIMEOUT_MS,
                              "statement_timeout": STATEMENT_TIMEOUT_MS,
                              "idle_in_transaction_session_timeout": IDLE_IN_TXN_TIMEOUT_MS},
              "create_schema_emitted": any("CREATE SCHEMA" in s.upper() for s in sent)})
        return 0
    except BaseException as ex:                   # noqa: BLE001  (incl. KeyboardInterrupt)
        try:
            session.rollback()
        except Exception:                          # noqa: BLE001
            pass
        emit({"phase": "load", "outcome": "ROLLED_BACK",
              "error_code": getattr(ex, "code", type(ex).__name__),
              "error": str(ex)[:300], "statements_attempted": len(sent)})
        return 2


if __name__ == "__main__":
    sys.exit(main())