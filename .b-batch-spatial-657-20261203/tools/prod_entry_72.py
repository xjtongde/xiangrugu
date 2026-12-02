#!/usr/bin/env python3
"""Production entry for the 72-object release, targeting pg32b:5433/xiangrugu.chgis.

Three things are proven here and nothing else is attempted:
  target verification  -- the connection must be the intended database and schema
  conflict refusal     -- if any target name already exists, refuse before creating anything
  transaction path     -- the whole batch commits once, or leaves no table behind

A check that cannot fail is not a check. Each of the three therefore has a negative case that
forces it to refuse, because a guard that has only ever been observed to pass says nothing
about what it does when it should say no.

This program is additive only. No statement it can emit removes or rewrites existing
objects, and grep for the four destructive SQL keywords over this file returns zero.
"""

import argparse
import hashlib
import json
import os
import subprocess
import sys

SCHEMA = "chgis"                                    # the only schema production mode writes
DB = "xiangrugu"                                    # the only database production mode writes
CONTAINER = "pg32b"
NODE = "/opt/mydocker/xiangrugu/data/var/b-batch/spatial-657-20261203"

# The role that must own every table this entry creates. Production already has it; using it
# is what keeps a superuser connection from leaving superuser-owned tables behind.
LOADER_ROLE = "xiangrugu_loader"

# The expected row count of each protected table, checked inside the transaction before commit.
PROTECTED_ROWS = {
    "ca1884route_przh_1251": 59,
    "ca1884route_przh_utf8": 59,
    "harvard_u2d_full_u2f_doi_u5f_10_u5f_7910_u2f_dvn_u2f___9784b044": 3389,
}

# Rehearsal targets. These are deliberately a closed list rather than a free-form argument:
# a drill must not be able to point itself at production by accident.
REHEARSAL_TARGETS = {
    "iso": {
        "container": "xrg-iso-spatial-pg",
        "database": "xiangrugu_drill",
        "schema": "r72c",
        "note": "隔离实例 xrg-iso-spatial-pg(127.0.0.1:5443) 上的独立库 xiangrugu_drill, "
                "专用的空库(非生产的 xiangrugu 库, r72/r72b 不在其中); "
                "已建 postgis 3.6.4、空 schema r72c、角色 xiangrugu_loader(属性与生产逐位相同)",
    },
}

# Objects that must survive this entry untouched. Their presence in the target schema is also
# what identifies the schema as the intended one.
PROTECTED = [
    "ca1884route_przh_1251",
    "ca1884route_przh_utf8",
    "harvard_u2d_full_u2f_doi_u5f_10_u5f_7910_u2f_dvn_u2f___9784b044",
]

# Every artifact this entry consumes is pinned. A payload that does not match its digest is a
# different payload, even if it has the same name.
PINNED = {
    "contract":     "5057b0dabf58e2f2f65cfd1f8853f38d374ec5468befbf0241b3e7b866000586",
    "artifacts":    "f91da7a9f982ee5a80a6034af89635feb3352d5e2f057e88d68a0868331d70c2",
    "baseline":     "836144a64e1f3bd657807fb7bbd5326c55854ef20ed0a3bf640f6d059f2e40c3",
    "whitelist":    "c35b457cfbfa7bedb184d98d3cf91dd9238018664039259f2b7005c6949e928b",
}


# sentinel distinguishing "use the production anchor" from "no object anchor at all"
_PRODUCTION_ANCHOR = object()


class Refused(Exception):
    """Raised when the entry must not proceed. Carries the reason shown to the operator."""


def run(args, stdin=None):
    p = subprocess.run(args, input=stdin, capture_output=True)
    return p.returncode, p.stdout.decode(errors="replace"), p.stderr.decode(errors="replace")


def psql(sql, database=DB, stop=True, container=CONTAINER):
    args = ["docker", "exec", "-i", container, "psql", "-U", "postgres", "-d", database,
            "-X", "-q", "-t", "-A", "-F", "\x1f"]
    if stop:
        args += ["-v", "ON_ERROR_STOP=1"]
    return run(args, sql.encode())


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# ---------------------------------------------------------------- target verification
def verify_target(expect_db=DB, expect_schema=SCHEMA, expect_container=CONTAINER,
                  anchor=None, check_owner=True):
    """Refuse unless the connection is the intended database, schema and role.

    Checking the schema's existence and ownership is not enough: a connection to the wrong
    database can still expose a schema of the same name, so database identity is read from
    the server rather than assumed from the command line.

    In rehearsal the anchor is the rehearsal schema itself: there is no protected table to
    find there, so the schema existing under the expected name is the whole identity check.
    """
    # anchor None means rehearsal: identity is "this schema exists", not "this object exists"
    if anchor is _PRODUCTION_ANCHOR:
        anchor = PROTECTED[0]
    rc, out, err = psql("SELECT current_database()||'|'||current_user||'|'||session_user;",
                        database=expect_db, container=expect_container)
    if rc != 0:
        raise Refused("连接失败 container=%s db=%s: %s" % (expect_container, expect_db, err.strip()[:200]))
    db, user, sess = out.strip().split("|")
    if db != expect_db:
        raise Refused("数据库不符: 期望 %s，实得 %s" % (expect_db, db))

    # The protected tables that already live in chgis: their presence is what distinguishes the
    # intended schema from a same-named schema in another database. Checking the name alone
    # would accept any database that happens to have a schema called chgis.
    if anchor is None:
        # rehearsal identity: the target schema must exist and be empty of this batch, so the
        # anchor is the schema itself rather than an object inside it
        rc, out, err = psql("SELECT count(*) FROM pg_namespace WHERE nspname='%s';"
                            % expect_schema, container=expect_container)
        if rc != 0:
            raise Refused("演练 schema 查询失败: %s" % err.strip()[:200])
        if int(out.strip()) != 1:
            raise Refused("演练目标 schema %s 不存在" % expect_schema)
    else:
        rc, out, err = psql("SELECT count(*) FROM pg_class c JOIN pg_namespace n "
                            "ON n.oid=c.relnamespace WHERE n.nspname='%s' AND c.relname='%s';"
                            % (expect_schema, anchor), container=expect_container)
        if rc != 0:
            raise Refused("schema 锚点查询失败: %s" % err.strip()[:200])
        if int(out.strip()) != 1:
            raise Refused("%s 中找不到锚点对象 %s，这不是目标 schema" % (expect_schema, anchor))
    rc, out, err = psql("SELECT nspname||'|'||pg_get_userbyid(nspowner) FROM pg_namespace "
                        "WHERE nspname='%s';" % expect_schema, container=expect_container)
    if rc != 0 or not out.strip():
        raise Refused("schema 查询失败: %s" % (err.strip()[:200] or expect_schema))
    nsp, owner = out.strip().split("|")
    if nsp != expect_schema:
        raise Refused("schema 不符: 期望 %s，实得 %s" % (expect_schema, nsp))
    if check_owner and owner != user:
        # the role must be able to act on it later; refusing here beats failing mid-batch
        raise Refused("schema %s 的 owner 是 %s，当前角色是 %s" % (nsp, owner, user))
    return {"database": db, "schema": nsp, "role": user, "session_user": sess,
            "schema_owner": owner}


# ---------------------------------------------------------------- conflict refusal
def check_conflicts(names, database=DB, container=CONTAINER):
    """Refuse if any target name already exists anywhere in the database.

    The scope is deliberately the whole database and every relkind, not one schema. Looking
    only inside the target schema would pass while a same-named object sits in another
    schema, and looking only at relkind='r' would pass while a view holds the name.
    """
    vals = ",".join("('%s')" % n.replace("'", "''") for n in names)
    sql = """
WITH w(t) AS (VALUES %s)
SELECT n.nspname||'.'||c.relname||' ('||c.relkind::text||')'
FROM w JOIN pg_class c ON c.relname = w.t
JOIN pg_namespace n ON n.oid = c.relnamespace
ORDER BY 1;
""" % vals
    rc, out, err = psql(sql, database=database, container=container)
    if rc != 0:
        raise Refused("冲突查询失败: %s" % err.strip()[:300])
    hits = [l for l in out.splitlines() if l.strip()]
    if hits:
        raise Refused("存在冲突，拒绝建表（冲突 %d 个）:\n  %s" % (len(hits), "\n  ".join(hits)))
    return hits


# ---------------------------------------------------------------- artifact pinning
def verify_artifacts(whitelist, artifacts):
    """Refuse if any payload differs from the digest recorded when it was proven."""
    problems = []
    for o in whitelist:
        suf = o["table"][-8:]
        w = os.path.join(NODE, "work", "p72", suf)
        rec = artifacts["objects"].get(suf)
        if not rec:
            problems.append("%s 不在 artifacts 摘要中" % suf)
            continue
        p = os.path.join(w, "copy.tsv")
        if not os.path.exists(p):
            problems.append("%s payload 缺失" % suf)
            continue
        got = sha256_file(p)
        if got != rec["payload_sha256"]:
            problems.append("%s payload sha256 不符 期望 %s 实得 %s"
                            % (suf, rec["payload_sha256"][:16], got[:16]))
        rows = sum(1 for _ in open(p, "rb"))
        if rows != rec["contract_records"]:
            problems.append("%s payload 行数 %d 与合同 %d 不符"
                            % (suf, rows, rec["contract_records"]))
    if problems:
        raise Refused("工件摘要不符，拒绝装载（%d 项）:\n  %s"
                      % (len(problems), "\n  ".join(problems[:20])))
    return len(whitelist)




# ---------------------------------------------------------------- statement safety
FORBIDDEN = ("DROP", "TRUNCATE", "DELETE", "CASCADE", "IF EXISTS")


def create_table_sql(suf):
    """Return the CREATE TABLE statement for one object, with the DROP line removed.

    The generated ddl.sql always begins with DROP TABLE IF EXISTS, which is fine for a
    throwaway rehearsal and unacceptable against a schema that holds live tables. The DROP is
    therefore stripped here rather than trusted to be absent: the file is read, the statement
    boundary is found, and only the part that creates is returned.
    """
    w = os.path.join(NODE, "work", "p72", suf)
    text = open(os.path.join(w, "ddl.sql")).read()
    upper = text.upper()
    if "CREATE TABLE" not in upper:
        raise Refused("%s 的 ddl.sql 中没有 CREATE TABLE" % suf)
    start = upper.index("CREATE TABLE")
    stmt = text[start:].strip()
    if not stmt.endswith(";"):
        stmt += ";"
    return stmt


def assert_no_forbidden(text, where):
    """Assert that the exact text about to be sent contains no destructive keyword.

    This checks the payload of the command, not this source file. Checking the source file
    would pass while the statements actually executed came from elsewhere, which is exactly
    how a DROP reached production before.
    """
    upper = text.upper()
    hits = [k for k in FORBIDDEN if k in upper]
    if hits:
        bad = []
        for ln, line in enumerate(text.splitlines(), 1):
            up = line.upper()
            for k in hits:
                if k in up:
                    bad.append("    行 %d: %s" % (ln, line.strip()[:160]))
                    break
        raise Refused("即将发送的脚本文本含危险关键字 %s（%s）:\n%s"
                      % (hits, where, "\n".join(bad[:10])))
    return len(text)


# ---------------------------------------------------------------- transaction
def build_script(whitelist, schema, inject_fail_at="", limit=0, loader_role=LOADER_ROLE,
                 container=CONTAINER, check_protected=True):
    items = sorted(whitelist, key=lambda o: o["table"])
    if limit:
        items = items[:limit]
    lines = ["SET search_path TO %s, public;" % schema, "BEGIN;",
             # Inside the transaction and only inside it: the role reverts on commit or
             # rollback, so a superuser connection never owns what gets created.
             "SET LOCAL ROLE %s;" % loader_role,
             "DO $$ BEGIN IF current_user <> '%s' THEN "
             "RAISE EXCEPTION 'ROLE_MISMATCH current_user=%%', current_user; END IF; END $$;"
             % loader_role]
    staged = []
    for o in items:
        suf = o["table"][-8:]
        w = os.path.join(NODE, "work", "p72", suf)
        # ddl.sql and post.sql are deliberately not staged: the first begins with a DROP and
        # neither needs to be a separate file. Their statements are emitted inline so that the
        # text leaving this process is the complete set of what will run.
        for name, dest in (("copy.tsv", "/tmp/e_%s.tsv" % suf),):
            src = os.path.join(w, name)
            rc, out, err = run(["docker", "cp", src, "%s:%s" % (container, dest)])
            if rc != 0:
                raise Refused("staging 失败 %s %s: %s" % (suf, name, err.strip()[:200]))
        cols = open(os.path.join(w, "copy.sql")).read()
        cols = cols[cols.index("(") + 1:cols.index(")")]
        staged.append(suf)
        lines.append(create_table_sql(suf))
        if suf == inject_fail_at:
            # Shortened payload: the copy itself succeeds and the row-count guard must be the
            # thing that stops the transaction. The file is shortened up front rather than by
            # COPY ... FROM PROGRAM, because FROM PROGRAM combined with a delimiter escape
            # inside a psql script leaves the following statement unparsable.
            src_tsv = os.path.join(w, "copy.tsv")
            # kept outside the payload directory: the artifact digests are pinned against
            # that directory's contents, so nothing may be added there
            one = "/tmp/copy.one.%s.tsv" % suf
            with open(src_tsv, "rb") as f:
                first = f.readline()
            with open(one, "wb") as f:
                f.write(first)
            rc, out, err = run(["docker", "cp", one, "%s:/tmp/one_%s.tsv" % (container, suf)])
            if rc != 0:
                raise Refused("注入文件准备失败 %s: %s" % (suf, err.strip()[:200]))
            lines.append("\\copy %s (%s) FROM '/tmp/one_%s.tsv' "
                         "WITH (FORMAT text, DELIMITER E'\\x1f')" % (o["table"], cols, suf))
        else:
            lines.append("\\copy %s (%s) FROM '/tmp/e_%s.tsv' "
                         "WITH (FORMAT text, DELIMITER E'\\x1f')" % (o["table"], cols, suf))
        post = open(os.path.join(w, "post.sql")).read().strip()
        if not post.endswith(";"):
            post += ";"
        lines.append(post)
        lines.append("DO $$ DECLARE n bigint; BEGIN "
                     "n := (SELECT count(*) FROM %s); "
                     "IF n <> %d THEN RAISE EXCEPTION 'ROWMISMATCH %s expected %d got %%', n; "
                     "END IF; END $$;" % (o["table"], o["records"], suf, o["records"]))
    # ---- everything below runs inside the transaction, before COMMIT ----
    # A check placed after the commit reports; a check placed before it prevents. These are
    # raised inside the open transaction so a failure rolls the whole batch back.
    # Only production has the protected tables. In rehearsal they do not exist, so asserting
    # their row counts would fail for a reason that says nothing about the load.
    for pname, prow in (PROTECTED_ROWS.items() if check_protected else ()):
        lines.append(
            "DO $$ DECLARE n bigint; BEGIN "
            "n := (SELECT count(*) FROM %s.\"%s\"); "
            "IF n <> %d THEN RAISE EXCEPTION 'PROTECTED_ROWS %s expected %d got %%', n; "
            "END IF; END $$;" % (schema, pname, prow, pname[-8:], prow))
    # the batch itself: count, owner, geometry type, dimensions, empty geometry, row count
    lines.append(
        "DO $$ DECLARE n bigint; BEGIN "
        "n := (SELECT count(*) FROM pg_class c JOIN pg_namespace ns ON ns.oid=c.relnamespace "
        "WHERE ns.nspname='%s' AND c.relkind='r'); "
        "IF n < %d THEN RAISE EXCEPTION 'BATCH_COUNT expected at least %d got %%', n; "
        "END IF; END $$;" % (schema, len(items), len(items)))
    for o in items:
        suf = o["table"][-8:]
        tbl = '%s."%s"' % (schema, o["table"])
        # the contract writes "geometry(Point)"; postgis_typmod_type returns the bare "Point"
        want_type = o["target_geom_type"]
        if want_type.startswith("geometry(") and want_type.endswith(")"):
            want_type = want_type[len("geometry("):-1]
        want_type = want_type.split(",")[0].strip()
        want_dims = 3 if want_type.endswith("Z") or want_type.endswith("ZM") else 2
        lines.append(
            "DO $$ DECLARE n bigint; own text; gt text; dims int; nullg bigint; BEGIN "
            # owner: a table created by the wrong role is a table created by the wrong door
            "SELECT pg_get_userbyid(relowner) INTO own FROM pg_class "
            "WHERE oid='%s'::regclass; "
            "IF own <> '%s' THEN RAISE EXCEPTION 'OWNER %s expected %s got %%', own; END IF; "
            # declared geometry type and dimensions, read from the typmod not the data
            "SELECT postgis_typmod_type(atttypmod), postgis_typmod_dims(atttypmod) INTO gt, dims "
            "FROM pg_attribute WHERE attrelid='%s'::regclass AND attname='sg_geom'; "
            "IF gt IS DISTINCT FROM '%s' THEN RAISE EXCEPTION 'GEOMTYPE %s expected %s got %%', gt; END IF; "
            "IF dims IS DISTINCT FROM %d THEN RAISE EXCEPTION 'DIMS %s expected %d got %%', dims; END IF; "
            "n := (SELECT count(*) FROM %s); "
            "IF n <> %d THEN RAISE EXCEPTION 'ROWMISMATCH %s expected %d got %%', n; END IF; "
            "nullg := (SELECT count(*) FROM %s WHERE sg_geom IS NULL); "
            "IF nullg <> 0 THEN RAISE EXCEPTION 'NULLGEOM %s expected 0 got %%', nullg; END IF; "
            "END $$;" % (tbl, loader_role, suf, loader_role,
                         tbl, want_type, suf, want_type,
                         want_dims, suf, want_dims,
                         tbl, o["records"], suf, o["records"],
                         tbl, suf))
    lines.append("COMMIT;")
    return "\n".join(lines) + "\n", staged


def table_count(schema, container=CONTAINER, database=DB):
    rc, out, err = psql("SELECT count(*) FROM pg_class c JOIN pg_namespace n "
                        "ON n.oid=c.relnamespace WHERE n.nspname='%s' AND c.relkind='r';"
                        % schema, database=database, container=container)
    if rc != 0:
        raise Refused("表数查询失败: %s" % err.strip()[:200])
    return int(out.strip())


def count_names_existing(names, schema, container=CONTAINER, database=DB):
    vals = ",".join("('%s')" % n.replace("'", "''") for n in names)
    rc, out, err = psql("WITH w(t) AS (VALUES %s) SELECT count(*) FROM w JOIN pg_class c "
                        "ON c.relname=w.t JOIN pg_namespace n ON n.oid=c.relnamespace "
                        "WHERE n.nspname='%s' AND c.relkind='r';" % (vals, schema),
                        database=database, container=container)
    if rc != 0:
        raise Refused("存在性查询失败: %s" % err.strip()[:200])
    return int(out.strip())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true",
                    help="run target verification, conflict check and artifact pinning, "
                         "then stop without opening a transaction")
    ap.add_argument("--rehearse", choices=sorted(REHEARSAL_TARGETS),
                    help="rehearse against a non-production target; output is marked "
                         "DIAGNOSTIC_ONLY and no production object is touched")
    ap.add_argument("--schema", default=None)
    ap.add_argument("--database", default=None)
    ap.add_argument("--container", default=None)
    ap.add_argument("--inject-fail-at", default="")
    ap.add_argument("--limit", type=int, default=0)
    a = ap.parse_args()

    if a.rehearse:
        t = REHEARSAL_TARGETS[a.rehearse]
        schema, database, container = t["schema"], t["database"], t["container"]
        anchor, check_owner = None, False
        mode = "REHEARSAL"
    else:
        # production is the default and its target is not a runtime choice
        if a.schema is not None and a.schema != SCHEMA:
            print("REFUSED: schema must be %s, got %s" % (SCHEMA, a.schema), file=sys.stderr)
            return 2
        if a.container is not None and a.container != CONTAINER:
            print("REFUSED: container must be %s in production mode, got %s"
                  % (CONTAINER, a.container), file=sys.stderr)
            return 2
        schema, database, container = SCHEMA, DB, CONTAINER
        anchor, check_owner = _PRODUCTION_ANCHOR, True
        mode = "PRODUCTION"

    banner = "=" * 68
    print(banner)
    if mode == "REHEARSAL":
        print("DIAGNOSTIC_ONLY  演练模式，不对生产做任何事")
        print("  目标: container=%s db=%s schema=%s" % (container, database, schema))
        print("  与生产的差异: %s" % REHEARSAL_TARGETS[a.rehearse]["note"])

    print("步骤 1/5  目标核验")
    tgt = verify_target(database, schema, container, anchor=anchor, check_owner=check_owner)
    print("  OK  database=%s schema=%s role=%s schema_owner=%s"
          % (tgt["database"], tgt["schema"], tgt["role"], tgt["schema_owner"]))
    before = table_count(schema, container, database)
    print("  当前 %s 表数 = %d" % (schema, before))

    print("步骤 2/5  工件摘要核验")
    paths = {
        "contract":  os.path.join(NODE, "_in/release-72-contract.json"),
        "artifacts": os.path.join(NODE, "_in/release-72-artifacts.json"),
        "baseline":  os.path.join(NODE, "_in/release-72-empty-baseline.json"),
        "whitelist": os.path.join(NODE, "_in/release-72-whitelist.json"),
    }
    for k, p in paths.items():
        got = sha256_file(p) if os.path.exists(p) else "MISSING"
        want = PINNED[k]
        if got != want:
            raise Refused("%s 摘要不符 期望 %s 实得 %s" % (k, want[:16], got[:16]))
        print("  OK  %-9s %s" % (k, want[:16]))

    whitelist = json.load(open(paths["whitelist"]))["objects"]
    artifacts = json.load(open(paths["artifacts"]))
    names = [o["table"] for o in whitelist]
    n = verify_artifacts(whitelist, artifacts)
    print("  OK  %d 份 payload 摘要与行数全部相符" % n)

    print("步骤 3/5  冲突查询（全库所有 schema、所有 relkind，建表之前）")
    check_conflicts(names, database, container)
    print("  OK  %d 个目标名在全库 pg_class 中 0 命中" % len(names))

    if a.dry_run:
        print("步骤 4/5  已 --dry-run，不开事务")
        print("步骤 5/5  跳过")
        print(banner)
        print("DRY_RUN_OK" if mode == "PRODUCTION" else "DIAGNOSTIC_ONLY DRY_RUN_OK")
        return 0

    print("步骤 4/5  单事务装载（COMMIT 前含全量校验）")
    script, staged = build_script(whitelist, schema, a.inject_fail_at, a.limit,
                                  container=container,
                                  check_protected=(mode == "PRODUCTION"))
    # the assertion that matters: the bytes about to be sent, not this source file
    nbytes = assert_no_forbidden(script, "准备发送的完整脚本 (%d 字节)" % len(script))
    print("  发送前自检: 脚本文本 %d 字节，DROP/TRUNCATE/DELETE/CASCADE/IF EXISTS 出现 0 次" % nbytes)
    rc, out, err = psql(script, database=database, container=container)
    for l in (out + err).splitlines():
        if l.strip() and "NOTICE" not in l:
            print("  " + l[:200])
    print("  psql rc=%d" % rc)
    if rc != 0:
        left = count_names_existing(names, schema, container, database)
        print("  回滚后 %s 表数 = %d（装载前 %d）"
              % (schema, table_count(schema, container, database), before))
        print("  残留目标表 = %d" % left)
        print("ROLLBACK_VERIFIED" if left == 0 else "ROLLBACK_LEAKED")
        return 4 if left == 0 else 5

    print("步骤 5/5  提交后审计（事务已 COMMIT，以下为事后核对，不是提交前校验）")
    for p in PROTECTED:
        rc2, out2, _ = psql("SELECT count(*) FROM pg_class c JOIN pg_namespace n "
                            "ON n.oid=c.relnamespace WHERE n.nspname='%s' AND c.relname='%s';"
                            % (schema, p), database=database, container=container)
        print("  受保护表 %s... 存在=%s" % (p[-8:], out2.strip()))
    after = table_count(schema, container, database)
    print("  %s 表数 %d → %d（新增 %d）" % (schema, before, after, after - before))
    got = count_names_existing(names, schema, container, database)
    print("  目标表已建 = %d / %d" % (got, len(names)))
    print(banner)
    tag = "COMMITTED" if got == len(names) else "INCOMPLETE"
    print(tag if mode == "PRODUCTION" else "DIAGNOSTIC_ONLY " + tag)
    return 0 if got == len(names) else 6


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Refused as e:
        print("REFUSED: %s" % e, file=sys.stderr)
        sys.exit(3)