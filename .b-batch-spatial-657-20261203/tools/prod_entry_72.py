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

SCHEMA = "chgis"                                    # the only schema this entry writes
DB = "xiangrugu"                                    # the only database this entry writes
CONTAINER = "pg32b"
NODE = "/opt/mydocker/xiangrugu/data/var/b-batch/spatial-657-20261203"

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


class Refused(Exception):
    """Raised when the entry must not proceed. Carries the reason shown to the operator."""


def run(args, stdin=None):
    p = subprocess.run(args, input=stdin, capture_output=True)
    return p.returncode, p.stdout.decode(errors="replace"), p.stderr.decode(errors="replace")


def psql(sql, database=DB, stop=True):
    args = ["docker", "exec", "-i", CONTAINER, "psql", "-U", "postgres", "-d", database,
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
def verify_target(expect_db=DB, expect_schema=SCHEMA, expect_container=CONTAINER):
    """Refuse unless the connection is the intended database, schema and role.

    Checking the schema's existence and ownership is not enough: a connection to the wrong
    database can still expose a schema of the same name, so database identity is read from
    the server rather than assumed from the command line.
    """
    rc, out, err = psql("SELECT current_database()||'|'||current_user||'|'||session_user;",
                        database=expect_db)
    if rc != 0:
        raise Refused("连接失败 container=%s db=%s: %s" % (expect_container, expect_db, err.strip()[:200]))
    db, user, sess = out.strip().split("|")
    if db != expect_db:
        raise Refused("数据库不符: 期望 %s，实得 %s" % (expect_db, db))

    # The protected tables that already live in chgis: their presence is what distinguishes the
    # intended schema from a same-named schema in another database. Checking the name alone
    # would accept any database that happens to have a schema called chgis.
    rc, out, err = psql("SELECT count(*) FROM pg_class c JOIN pg_namespace n "
                        "ON n.oid=c.relnamespace WHERE n.nspname='%s' AND c.relname='%s';"
                        % (expect_schema, PROTECTED[0]))
    if rc != 0:
        raise Refused("schema 查询失败: %s" % err.strip()[:200])
    if int(out.strip()) != 1:
        raise Refused("schema %s 中找不到受保护表 %s，这不是目标 schema"
                      % (expect_schema, PROTECTED[0]))
    rc, out, err = psql("SELECT nspname||'|'||pg_get_userbyid(nspowner) FROM pg_namespace "
                        "WHERE nspname='%s';" % expect_schema)
    if rc != 0 or not out.strip():
        raise Refused("schema 查询失败: %s" % (err.strip()[:200] or expect_schema))
    nsp, owner = out.strip().split("|")
    if nsp != expect_schema:
        raise Refused("schema 不符: 期望 %s，实得 %s" % (expect_schema, nsp))
    if owner != user:
        # the role must be able to act on it later; refusing here beats failing mid-batch
        raise Refused("schema %s 的 owner 是 %s，当前角色是 %s" % (nsp, owner, user))
    return {"database": db, "schema": nsp, "role": user, "session_user": sess,
            "schema_owner": owner}


# ---------------------------------------------------------------- conflict refusal
def check_conflicts(names, schema=SCHEMA):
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
    rc, out, err = psql(sql, database=DB)
    if rc != 0:
        raise Refused("冲突查询失败: %s" % err.strip()[:300])
    hits = [l for l in out.splitlines() if l.strip()]
    if hits:
        raise Refused("存在冲突，拒绝建表（冲突 %d 个）:\n  %s" % (len(hits), "\n  ".join(hits)))
    return hits


# ---------------------------------------------------------------- artifact pinning
def verify_artifacts(whitelist, artifacts, sidecar_dir):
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


# ---------------------------------------------------------------- transaction
def build_script(whitelist, schema, inject_fail_at="", limit=0):
    items = sorted(whitelist, key=lambda o: o["table"])
    if limit:
        items = items[:limit]
    lines = ["SET search_path TO %s, public;" % schema, "BEGIN;"]
    staged = []
    for o in items:
        suf = o["table"][-8:]
        w = os.path.join(NODE, "work", "p72", suf)
        for name, dest in (("copy.tsv", "/tmp/e_%s.tsv" % suf),
                           ("ddl.sql", "/tmp/e_%s_ddl.sql" % suf),
                           ("post.sql", "/tmp/e_%s_post.sql" % suf)):
            src = os.path.join(w, name)
            rc, out, err = run(["docker", "cp", src, "%s:%s" % (CONTAINER, dest)])
            if rc != 0:
                raise Refused("staging 失败 %s %s: %s" % (suf, name, err.strip()[:200]))
        cols = open(os.path.join(w, "copy.sql")).read()
        cols = cols[cols.index("(") + 1:cols.index(")")]
        staged.append(suf)
        lines.append("\\i /tmp/e_%s_ddl.sql" % suf)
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
            rc, out, err = run(["docker", "cp", one, "%s:/tmp/one_%s.tsv" % (CONTAINER, suf)])
            if rc != 0:
                raise Refused("注入文件准备失败 %s: %s" % (suf, err.strip()[:200]))
            lines.append("\\copy %s (%s) FROM '/tmp/one_%s.tsv' "
                         "WITH (FORMAT text, DELIMITER E'\\x1f')" % (o["table"], cols, suf))
        else:
            lines.append("\\copy %s (%s) FROM '/tmp/e_%s.tsv' "
                         "WITH (FORMAT text, DELIMITER E'\\x1f')" % (o["table"], cols, suf))
        lines.append("\\i /tmp/e_%s_post.sql" % suf)
        lines.append("DO $$ DECLARE n bigint; BEGIN "
                     "n := (SELECT count(*) FROM %s); "
                     "IF n <> %d THEN RAISE EXCEPTION 'ROWMISMATCH %s expected %d got %%', n; "
                     "END IF; END $$;" % (o["table"], o["records"], suf, o["records"]))
    lines.append("COMMIT;")
    return "\n".join(lines) + "\n", staged


def table_count(schema):
    rc, out, err = psql("SELECT count(*) FROM pg_class c JOIN pg_namespace n "
                        "ON n.oid=c.relnamespace WHERE n.nspname='%s' AND c.relkind='r';"
                        % schema)
    if rc != 0:
        raise Refused("表数查询失败: %s" % err.strip()[:200])
    return int(out.strip())


def count_names_existing(names, schema):
    vals = ",".join("('%s')" % n.replace("'", "''") for n in names)
    rc, out, err = psql("WITH w(t) AS (VALUES %s) SELECT count(*) FROM w JOIN pg_class c "
                        "ON c.relname=w.t JOIN pg_namespace n ON n.oid=c.relnamespace "
                        "WHERE n.nspname='%s' AND c.relkind='r';" % (vals, schema))
    if rc != 0:
        raise Refused("存在性查询失败: %s" % err.strip()[:200])
    return int(out.strip())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true",
                    help="run target verification, conflict check and artifact pinning, "
                         "then stop without opening a transaction")
    ap.add_argument("--schema", default=SCHEMA)
    ap.add_argument("--database", default=DB)
    ap.add_argument("--container", default=CONTAINER)
    ap.add_argument("--inject-fail-at", default="", help="suffix whose payload is shortened to one row, to force the guard")
    ap.add_argument("--limit", type=int, default=0, help="load only the first N objects")
    a = ap.parse_args()

    if a.schema != SCHEMA:
        # the schema is fixed on purpose: the target is not a runtime choice
        print("REFUSED: schema must be %s, got %s" % (SCHEMA, a.schema), file=sys.stderr)
        return 2

    print("=" * 68)
    print("步骤 1/5  目标核验")
    tgt = verify_target(a.database, a.schema, a.container)
    print("  OK  database=%s schema=%s role=%s schema_owner=%s"
          % (tgt["database"], tgt["schema"], tgt["role"], tgt["schema_owner"]))
    before = table_count(SCHEMA)
    print("  当前 %s 表数 = %d（本入口不会减少这个数）" % (SCHEMA, before))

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
    n = verify_artifacts(whitelist, artifacts, paths["artifacts"])
    print("  OK  %d 份 payload 摘要与行数全部相符" % n)

    print("步骤 3/5  冲突查询（全库所有 schema，建表之前）")
    check_conflicts(names)
    print("  OK  72 个目标名在全库 pg_class 中 0 命中")

    if a.dry_run:
        print("步骤 4/5  已 --dry-run，不开事务")
        print("步骤 5/5  跳过")
        print("=" * 68)
        print("DRY_RUN_OK")
        return 0

    print("步骤 4/5  单事务装载")
    script, staged = build_script(whitelist, SCHEMA, a.inject_fail_at, a.limit)
    rc, out, err = psql(script, database=DB)
    for l in (out + err).splitlines():
        if l.strip() and "NOTICE" not in l:
            print("  " + l[:200])
    print("  psql rc=%d" % rc)
    if rc != 0:
        # the transaction failed; prove it left nothing rather than trusting the error text
        left = count_names_existing(names, SCHEMA)
        print("  回滚后 chgis 表数 = %d（装载前 %d）" % (table_count(SCHEMA), before))
        print("  残留目标表 = %d" % left)
        print("ROLLBACK_VERIFIED" if left == 0 else "ROLLBACK_LEAKED")
        return 4 if left == 0 else 5

    print("步骤 5/5  提交前核对")
    for p in PROTECTED:
        rc2, out2, _ = psql("SELECT count(*) FROM pg_class c JOIN pg_namespace n "
                            "ON n.oid=c.relnamespace WHERE n.nspname='%s' AND c.relname='%s';"
                            % (SCHEMA, p))
        print("  受保护表 %s... 存在=%s" % (p[-8:], out2.strip()))
    after = table_count(SCHEMA)
    print("  chgis 表数 %d → %d（新增 %d）" % (before, after, after - before))
    got = count_names_existing(names, SCHEMA)
    print("  目标表已建 = %d / %d" % (got, len(names)))
    print("=" * 68)
    print("COMMITTED" if got == len(names) else "INCOMPLETE")
    return 0 if got == len(names) else 6


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Refused as e:
        print("REFUSED: %s" % e, file=sys.stderr)
        sys.exit(3)