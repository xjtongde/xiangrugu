r"""Release entry for the 27-table tabular batch.

Derived from prod_entry_tabular_116.py. The gates, the psql session discipline, the
single-transaction write and the rollback path are carried over unchanged; what differs is
the batch it releases and the shape of the contract it reads.

The 116 contract stores a target schema, a target table and a typed column list per object.
The 27-table contract stores the table name as the key, with the payload digest and the
column names as strings. Both express the same thing, so the adaptation is confined to
reading those fields, not to how they are checked.

Two constants carry evidence rather than configuration. BASELINE_ROWS is the harv row count
measured before this batch, 383019, so a surprise elsewhere in the schema stops the run
instead of being discovered later. EXPECTED_CONTRACT_SHA pins the contract these payloads
were digested into, so a contract edited after the payloads can never be loaded.

Defaults target the isolated instance. A production run must pass the production port and
container explicitly; the baseline gates then verify the state they expect.
"""
import argparse
import hashlib
import json
import os
import subprocess
import sys

IMAGE = "xiangrugu@sha256:2ba6c23602bc1e176607ab8d56fa53f0110b6a33ac2fff25f205837626350d03"
# This is the sha256 of the contract FILE BYTES, because that is what the gate hashes.
# The generator also records a contract_sha256 over the canonical content with that field
# removed; the two are different numbers by construction, and pinning the file digest is
# the stricter of the two since it fixes the exact artefact that ships.
EXPECTED_CONTRACT_SHA = "cca3213713d355e9d7091f0c0e93a435696894c9fecfadc1930af8a696bdd2ec"
EXPECTED_TABLES = 27
EXPECTED_ROWS = 103998
BASELINE = {"cbdb": 78, "harv": 129, "chgis": 3}
BASELINE_ROWS = {"harv": 383019, "chgis": 3507}
FORBIDDEN = "nima_feat_desig"


_CURRENT_EV = None


class Stop(Exception):
    """Abort with a reason. Carries the evidence gathered so far so a failed run still
    leaves a machine-readable record -- the first version only wrote --out on success,
    which lost exactly the records that matter most."""

    def __init__(self, msg, ev=None):
        super().__init__(msg)
        self.ev = ev if ev is not None else _CURRENT_EV


def sh(cmd, env=None):
    p = subprocess.run(cmd, capture_output=True, text=True, env=env)
    if p.returncode != 0:
        raise Stop("command failed (%s): %s" % (" ".join(cmd[:3]), p.stderr[-400:]))
    return p


class Psql:
    """One long-lived psql process, so BEGIN...COMMIT spans every statement."""

    def __init__(self, prefix, set_role, env):
        self.p = subprocess.Popen(
            prefix + ["-X", "-q", "-t", "--csv", "-v", "ON_ERROR_STOP=1"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, bufsize=1, env=env)
        self.n = 0
        self.err = []
        if set_role:
            self.exec('SET ROLE "%s"' % set_role)

    def _sentinel(self):
        self.n += 1
        tag = "XRG_SENT_%d" % self.n
        self.p.stdin.write("SELECT '%s';\n" % tag)
        self.p.stdin.flush()
        out = []
        while True:
            line = self.p.stdout.readline()
            if not line:
                err = ""
                try:
                    self.p.stdin.close()
                except Exception:
                    pass
                err = self.p.stderr.read() or ""
                raise Stop("session died: %s" % err[-300:])
            if line.rstrip("\n") == tag:
                return out
            out.append(line.rstrip("\n"))

    def exec(self, sql):
        self.p.stdin.write(sql.rstrip(";") + ";\n")
        return self._sentinel()

    def row(self, sql):
        rows = self.exec(sql)
        return cells(rows[0])[0] if rows else None

    def rows(self, sql):
        return [cells(r) for r in self.exec(sql)]

    def copy(self, table_qualified, columns, data):
        r"""Use psql's \copy, not server-side COPY FROM STDIN.

        Server-side COPY cannot be driven through this pipe: psql does not split a
        non-interactive stdin into statement text and copy data, so the payload gets
        parsed as SQL and the terminator line is reported as an invalid command.
        \copy is handled by psql client-side, which is the path the first-batch loader
        used (first_batch_loader.PsqlSession.copy_from).

        Format is COPY text (the default), because the payload is already exactly that:
        esc() escaped backslash first and then TAB/CR/LF, and empty fields are empty
        strings rather than \N. No quoting is involved, so no QUOTE/ESCAPE overrides.
        """
        colspec = "(%s)" % ", ".join('"%s"' % c for c in columns)
        self.p.stdin.write(r"\copy " + table_qualified + " " + colspec + " FROM STDIN\n")
        self.p.stdin.write(data)
        if not data.endswith("\n"):
            self.p.stdin.write("\n")
        self.p.stdin.write("\\.\n")
        self._sentinel()

    def close(self):
        try:
            self.p.stdin.write("\\q\n")
            self.p.stdin.flush()
        except Exception:
            pass
        try:
            self.p.wait(timeout=10)
        except Exception:
            self.p.kill()


def cells(line):
    if line.startswith('"') and line.endswith('"') and len(line) >= 2:
        return [line[1:-1]]
    return line.split(",")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--artifacts", required=True)
    ap.add_argument("--connect-user", required=True)
    ap.add_argument("--set-role", default="xiangrugu_loader")
    ap.add_argument("--expect-superuser", choices=("true", "false"), required=True)
    ap.add_argument("--port", type=int, default=5433)
    ap.add_argument("--db", default="xiangrugu")
    ap.add_argument("--password-container", default="pg32b")
    ap.add_argument("--inject-failure", default=None)
    ap.add_argument("--baseline-tables", default=None,
                    help="JSON overriding BASELINE, e.g. '{\"cbdb\":0,\"harv\":0,\"chgis\":0}'. "
                         "Only for verifying gate behaviour on a test instance; the "
                         "production baseline is the default and the evidence records "
                         "which values were used.")
    ap.add_argument("--baseline-rows", default=None,
                    help="JSON overriding BASELINE_ROWS, same purpose.")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--out", default=None)
    a = ap.parse_args()

    global _CURRENT_EV
    ev = {"gates": {}}
    _CURRENT_EV = ev
    art = os.path.abspath(a.artifacts)

    # The baseline is evidence, not configuration: it is what the target instance held
    # before this batch. A test instance holds something else, so the values can be
    # overridden, but the override is recorded in the evidence so a reader can tell a
    # production run from a gate rehearsal instead of having to guess.
    baseline_tables = dict(BASELINE)
    baseline_rows = dict(BASELINE_ROWS)
    baseline_overridden = False
    if a.baseline_tables:
        baseline_tables = json.loads(a.baseline_tables)
        baseline_overridden = True
    if a.baseline_rows:
        baseline_rows = json.loads(a.baseline_rows)
        baseline_overridden = True
    ev["baseline"] = {"tables": baseline_tables, "rows": baseline_rows,
                      "overridden": baseline_overridden,
                      "production_defaults": {"tables": BASELINE,
                                              "rows": BASELINE_ROWS}}
    contract_blob = open(os.path.join(art, "contract-tabular-27.json"), "rb").read()
    contract_sha = hashlib.sha256(contract_blob).hexdigest()

    # ---- gate 1 ----
    cid = sh(["docker", "inspect", "--format", "{{.Id}}", a.password_container]).stdout.strip()
    ports = sh(["docker", "port", a.password_container, "5432/tcp"]).stdout.strip()
    g1 = {"password_container": a.password_container, "container_id": cid,
          "host_port": a.port, "mapping": ports,
          "port_served_by_this_container": (":%d" % a.port) in ports}
    ev["gates"]["1_target_instance"] = g1
    if not g1["port_served_by_this_container"]:
        raise Stop("GATE1: port %d not published by %s (%s)"
                   % (a.port, a.password_container, ports))

    raw_env = sh(["docker", "inspect", "--format",
                  "{{range .Config.Env}}{{println .}}{{end}}", a.password_container]).stdout
    pw = next((l.split("=", 1)[1] for l in raw_env.splitlines()
               if l.startswith("POSTGRES_PASSWORD=")), None)
    if not pw:
        raise Stop("GATE1: no credential env on %s" % a.password_container)
    # credential travels in the process environment only: never argv, log or evidence
    env = {**os.environ, "PGPASSWORD": pw}
    ev["auth"] = {"method": "scram-sha-256 via published port",
                  "password_channel": "docker inspect -> process env -> docker run -e PGPASSWORD (valueless)",
                  "password_committed": False, "password_in_argv": False}

    prefix = ["docker", "run", "--rm", "-i", "--network", "host", "-e", "PGPASSWORD",
              IMAGE, "psql", "-h", "127.0.0.1", "-p", str(a.port),
              "-U", a.connect_user, "-d", a.db]

    # ---- gate 2 ----
    p0 = Psql(prefix, None, env)
    try:
        cu, su, db, iport, addr, is_super = p0.row(
            "SELECT current_user || '|' || session_user || '|' || current_database() || '|' || "
            "current_setting('port') || '|' || coalesce(inet_server_addr()::text,'unix') || '|' || "
            "(SELECT rolsuper::text FROM pg_roles WHERE rolname=current_user)").split("|")
        ev["gates"]["2_identity"] = {
            "current_user": cu, "session_user": su, "dbname": db, "internal_port": iport,
            "server_addr": addr, "is_superuser": is_super,
            "declared_connect_user": a.connect_user,
            "declared_expect_superuser": a.expect_superuser}
        if db != a.db:
            raise Stop("GATE2: db %r != %r" % (db, a.db))
        if is_super != a.expect_superuser:
            raise Stop("GATE2: is_superuser=%s but caller declared %s; refusing to guess"
                       % (is_super, a.expect_superuser))
        if su != a.connect_user:
            raise Stop("GATE2: session_user %r != declared %r" % (su, a.connect_user))
    finally:
        p0.close()

    # ---- gate 3 ----
    if contract_sha != EXPECTED_CONTRACT_SHA:
        raise Stop("GATE3: contract sha %s != %s" % (contract_sha, EXPECTED_CONTRACT_SHA))
    contract = json.loads(contract_blob)["objects"]
    if len(contract) != EXPECTED_TABLES:
        raise Stop("GATE3: %d tables != %d" % (len(contract), EXPECTED_TABLES))

    # Normalise the 27-table contract into the shape the rest of this file expects.
    # The 116 contract carried a target schema, a target table and a typed column list
    # per object; here the key is the table name and the columns are bare strings.
    # Every column is text because the payload is text: the source cells were rendered
    # to text and COPY loads text, so declaring text states what is actually stored
    # rather than asserting a type nobody verified.
    for _t in contract:
        _e = contract[_t]
        if "columns" not in _e or not _e["columns"]:
            raise Stop("GATE3: no columns declared for %s" % _t)
        if len(_e["columns"]) != _e["ncols"]:
            raise Stop("GATE3: %s declares %d columns but %d ncols"
                       % (_t, len(_e["columns"]), _e["ncols"]))
        _e.setdefault("target_schema", "harv")
        _e.setdefault("target_table", _t)
        _e.setdefault("row_count", _e["rows"])
        _e["columns"] = [{"target_column": _c, "pg_type": "text"}
                         for _c in _e["columns"]]
    g3 = {"contract_sha256": contract_sha, "tables": len(contract), "payload": {}}
    for t in sorted(contract):
        pf = os.path.join(art, "%s.payload.tsv" % t)
        if not os.path.exists(pf):
            raise Stop("GATE3: missing payload for %s" % t)
        h = hashlib.sha256(open(pf, "rb").read()).hexdigest()
        g3["payload"][t] = {"sha256": h, "match": h == contract[t]["payload_sha256"]}
        if h != contract[t]["payload_sha256"]:
            raise Stop("GATE3: payload sha mismatch for %s" % t)
    g3["payload_ok"] = sum(1 for v in g3["payload"].values() if v["match"])
    ev["gates"]["3_artefacts"] = g3

    # ---- gate 6 ----
    bad = [t for t in contract if FORBIDDEN in t]
    ev["gates"]["6_nima_excluded"] = {"forbidden_substring": FORBIDDEN, "in_batch": len(bad)}
    if bad:
        raise Stop("GATE6: forbidden object in batch: %s" % bad)

    # ---- gates 4,5,7,8 in one session with the role already switched ----
    # CONSTRAINT 1: SET ROLE at session open, therefore BEFORE BEGIN; both identities printed.
    p2 = Psql(prefix, a.set_role, env)
    try:
        cu, su2, cu_super = p2.row(
            "SELECT current_user || '|' || session_user || '|' || "
            "(SELECT rolsuper::text FROM pg_roles WHERE rolname=current_user)").split("|")
        ev["gates"]["7_role_switch"] = {
            "current_user": cu, "session_user": su2,
            "current_user_is_superuser": cu_super,
            "required_current_user": a.set_role,
            "required_session_user": a.connect_user}
        if cu != a.set_role:
            raise Stop("GATE7: current_user %r != %r" % (cu, a.set_role))
        if su2 != a.connect_user:
            raise Stop("GATE7: session_user %r != %r" % (su2, a.connect_user))

        can_create, can_usage = p2.row(
            "SELECT has_schema_privilege(current_user,'harv','CREATE') || '|' || "
            "has_schema_privilege(current_user,'harv','USAGE')").split("|")
        ev["gates"]["8_schema_privilege"] = {
            "current_user": cu, "harv_CREATE": can_create, "harv_USAGE": can_usage}
        # psql --csv renders booleans as true/false, not the SQL text t/f
        if can_create not in ("t", "true"):
            raise Stop("GATE8: %s lacks CREATE on harv" % cu)

        existing = [r[0] for r in p2.rows(
            "SELECT c.relname FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace "
            "WHERE n.nspname='harv' AND c.relname IN (%s)"
            % ",".join("'%s'" % t.replace("'", "''") for t in contract))]
        ev["gates"]["4_no_name_conflict"] = {"checked": len(contract),
                                             "existing": sorted(existing),
                                             "count": len(existing)}
        if existing:
            raise Stop("GATE4: target tables already exist: %s -- no DROP, no overwrite"
                       % sorted(existing))

        # NOTE: query pg_class, not information_schema.tables. After SET ROLE the
        # session runs as xiangrugu_loader, which has no USAGE on schema cbdb, so
        # information_schema.tables silently omits cbdb (it filters by ACL) and the
        # baseline check would compare against a list that cannot contain cbdb at all.
        # pg_class is visible in full regardless of schema privileges.
        # Drive the count from pg_namespace, not from pg_class. A schema that exists but
        # holds no tables produces no row in a pg_class grouping, so counting that way
        # reports "no such schema" and "empty schema" identically as None. Left join, so
        # an empty schema reports 0 and a missing one is still distinguishable.
        counts = {r[0]: int(r[1]) for r in p2.rows(
            "SELECT n.nspname, count(c.oid) FROM pg_namespace n "
            "LEFT JOIN pg_class c ON c.relnamespace = n.oid AND c.relkind='r' "
            "WHERE n.nspname NOT IN ('pg_catalog','information_schema') "
            "GROUP BY 1 ORDER BY 1")}

        def schema_rows(sch):
            return int(p2.row(
                "SELECT coalesce(sum((xpath('/row/c/text()', query_to_xml("
                "'SELECT count(*) AS c FROM '||quote_ident(n.nspname)||'.'||quote_ident(c.relname),"
                "false,true,'')))[1]::text::bigint),0) "
                "FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace "
                "WHERE n.nspname='%s' AND c.relkind='r'" % sch))

        rows_h, rows_c = schema_rows("harv"), schema_rows("chgis")
        ev["gates"]["5_existing_untouched"] = {
            "schema_tables": counts, "harv_rows": rows_h, "chgis_rows": rows_c,
            "baseline_tables": baseline_tables, "baseline_rows": baseline_rows}
        for sch, n in baseline_tables.items():
            if counts.get(sch) != n:
                raise Stop("GATE5: schema %s has %s tables, baseline %d"
                           % (sch, counts.get(sch), n))
        for sch, n in baseline_rows.items():
            got = rows_h if sch == "harv" else rows_c
            if got != n:
                raise Stop("GATE5: %s has %d rows, baseline %d" % (sch, got, n))

        if a.dry_run:
            ev["phase"] = "dry-run-complete"
            print(json.dumps(ev, ensure_ascii=False, sort_keys=True, indent=1))
            if a.out:
                open(a.out, "w").write(json.dumps(ev, ensure_ascii=False, indent=1))
            print("DRY_RUN=OK  GATES=8_PREWRITE_PASSED")
            return 0

        # ---- write phase: one transaction ----
        ev["phase"] = "write"
        payloads = {}
        for t in contract:
            data = open(os.path.join(art, "%s.payload.tsv" % t), "rb").read().decode("utf-8")
            if a.inject_failure == t:
                # keep only the first row, so the row count check must catch it
                data = data.split("\n")[0] + "\n"
                ev["injected_failure"] = t
            payloads[t] = data

        sess = Psql(prefix, a.set_role, env)
        try:
            sess.exec("BEGIN")
            try:
                sess.exec("SET LOCAL lock_timeout = 5000")
                sess.exec("SET LOCAL statement_timeout = 120000")
                ev["set_local_readback"] = {
                    w: sess.row("SELECT current_setting('%s')" % w)
                    for w in ("lock_timeout", "statement_timeout")}
                written = {}
                for t in sorted(contract):
                    e = contract[t]
                    sch, tbl = e["target_schema"], e["target_table"]
                    tbl_cols = [c["target_column"] for c in e["columns"]]
                    sess.exec('CREATE TABLE "%s"."%s" (%s)' % (
                        sch, tbl,
                        ", ".join('"%s" %s' % (c["target_column"], c["pg_type"])
                                  for c in e["columns"])))
                    sess.copy('"%s"."%s"' % (sch, tbl), tbl_cols, payloads[t])
                    written[t] = e

                mismatches = []
                owners = {}
                total = 0
                for t in sorted(written):
                    e = written[t]
                    n = int(sess.row('SELECT count(*) FROM "%s"."%s"'
                                     % (e["target_schema"], e["target_table"])))
                    total += n
                    if n != e["row_count"]:
                        mismatches.append({"table": t, "got": n,
                                           "expected": e["row_count"]})
                    own = sess.row(
                        "SELECT pg_get_userbyid(c.relowner) FROM pg_class c "
                        "JOIN pg_namespace n ON n.oid=c.relnamespace "
                        "WHERE n.nspname='%s' AND c.relname='%s'"
                        % (e["target_schema"], e["target_table"]))
                    owners[t] = own
                    if own != a.set_role:
                        raise Stop("GATE9: owner of %s is %r, expected %r"
                                   % (t, own, a.set_role))
                cu_commit = sess.row("SELECT current_user")
                ev["gates"]["9_table_owner"] = {
                    "expected": a.set_role,
                    "all_match": all(v == a.set_role for v in owners.values()),
                    "sample": {k: owners[k] for k in sorted(owners)[:3]}}
                ev["write"] = {"tables": len(written), "total_rows": total,
                               "expected_total": EXPECTED_ROWS,
                               "current_user_at_commit": cu_commit,
                               "row_mismatches": mismatches}
                if cu_commit != a.set_role:
                    raise Stop("CONSTRAINT2: current_user drifted to %r" % cu_commit)
                if mismatches:
                    raise Stop("WRITE: row mismatch %s" % mismatches)
                if total != EXPECTED_ROWS:
                    raise Stop("WRITE: total %d != %d" % (total, EXPECTED_ROWS))
                sess.exec("COMMIT")
                ev["status"] = "COMMITTED"
            except BaseException as exc:
                try:
                    sess.exec("ROLLBACK")
                    ev["rollback"] = "issued"
                except Exception as e2:
                    ev["rollback"] = "failed: %s" % e2
                ev["status"] = "ROLLED_BACK"
                ev["error"] = str(exc)[:600]
                raise
        finally:
            sess.close()
    finally:
        p2.close()

    p3 = Psql(prefix, None, env)
    try:
        counts_after = {r[0]: int(r[1]) for r in p3.rows(
            "SELECT n.nspname, count(*) FROM pg_class c "
            "JOIN pg_namespace n ON n.oid=c.relnamespace "
            "WHERE n.nspname NOT IN ('pg_catalog','information_schema') "
            "AND c.relkind='r' GROUP BY 1 ORDER BY 1")}
        ev["post_commit"] = {"schema_tables": counts_after,
                             "cbdb_unchanged": counts_after.get("cbdb") == baseline_tables.get("cbdb")}
    finally:
        p3.close()
    print(json.dumps(ev, ensure_ascii=False, sort_keys=True, indent=1))
    if a.out:
        open(a.out, "w").write(json.dumps(ev, ensure_ascii=False, indent=1))
    print("STATUS=%s TABLES=%d ROWS=%d"
          % (ev.get("status"), ev.get("write", {}).get("tables", 0),
             ev.get("write", {}).get("total_rows", 0)))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Stop as e:
        print("STOP: %s" % e)
        ev = e.ev
        if ev is not None:
            ev["status"] = ev.get("status") or "STOPPED"
            ev["stop_reason"] = str(e)[:600]
            print(json.dumps(ev, ensure_ascii=False, sort_keys=True, indent=1))
            out = None
            for i, arg in enumerate(sys.argv):
                if arg == "--out" and i + 1 < len(sys.argv):
                    out = sys.argv[i + 1]
            if out:
                try:
                    open(out, "w").write(json.dumps(ev, ensure_ascii=False, indent=1))
                except Exception as werr:
                    print("WARN: could not write %s: %s" % (out, werr))
        sys.exit(3)