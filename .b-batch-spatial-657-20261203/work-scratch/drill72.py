#!/usr/bin/env python3
"""Negative drills for the production entry: force each of its three guards to refuse.

A guard observed only in the passing direction is not evidence of anything. Each drill
constructs the exact condition the guard exists to catch and records what the entry did,
including whether it left anything behind.
"""

import json
import os
import subprocess
import sys

ENTRY = "/tmp/prod_entry_72.py"
CONTAINER = "pg32b"
DB = "xiangrugu"
TMP_SCHEMA = "chgis_drill"
WL = json.load(open("/opt/mydocker/xiangrugu/data/var/b-batch/spatial-657-20261203"
                    "/_in/release-72-whitelist.json"))["objects"]
TARGET_NAME = sorted(o["table"] for o in WL)[0]


def psql(sql, database=DB, container=CONTAINER):
    p = subprocess.run(["docker", "exec", "-i", container, "psql", "-U", "postgres",
                        "-d", database, "-X", "-q", "-t", "-A", "-v", "ON_ERROR_STOP=1"],
                       input=sql.encode(), capture_output=True)
    return p.returncode, p.stdout.decode(errors="replace"), p.stderr.decode(errors="replace")


def entry(*args):
    p = subprocess.run(["python3", ENTRY] + list(args), capture_output=True)
    return p.returncode, p.stdout.decode(errors="replace"), p.stderr.decode(errors="replace")


def chgis_table_count():
    rc, out, _ = psql("SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace "
                      "WHERE n.nspname='chgis' AND c.relkind='r';")
    return int(out.strip()) if rc == 0 else -1


def report(title, rc, out, err):
    print("-" * 68)
    print("【%s】 退出码 rc=%d" % (title, rc))
    print("--- stdout ---")
    for l in out.splitlines():
        if l.strip():
            print("  " + l)
    print("--- stderr ---")
    for l in err.splitlines():
        if l.strip():
            print("  " + l)


print("=" * 68)
print("负例演练：三个守卫各强制触发一次")
print("守卫存在与否，只有拒绝的时候才能看出来")
print("=" * 68)

before = chgis_table_count()
print("演练开始前 chgis 表数 = %d" % before)

# ---------------------------------------------------------------- 负例 1：目标核验
print()
print("### 负例 1：目标核验 —— 连接指向错误的数据库 / 错误的 schema")
results1 = []
for label, args in [
    # postgres also holds a schema called chgis, so a name-only check would accept it.
    # the entry now requires the protected table to be present in that schema.
    ("错误数据库 postgres（该库里也有 chgis）", ["--database", "postgres", "--dry-run"]),
    ("错误 schema harv", ["--schema", "harv", "--dry-run"]),
]:
    rc, out, err = entry(*args)
    report(label, rc, out, err)
    results1.append((label, rc, "REFUSED" in err, chgis_table_count()))

# ---------------------------------------------------------------- 负例 2：冲突拒绝
print()
print("### 负例 2：冲突拒绝 —— 造一张与目标同名的表，入口必须拒绝且一张都不建")
rc, _, err = psql("CREATE SCHEMA IF NOT EXISTS %s;" % TMP_SCHEMA)
print("  准备临时 schema %s rc=%d" % (TMP_SCHEMA, rc))
rc, _, err = psql('CREATE TABLE %s."%s" (id int);' % (TMP_SCHEMA, TARGET_NAME))
print("  在 %s 造同名表 %s... rc=%d %s"
      % (TMP_SCHEMA, TARGET_NAME[-8:], rc, err.strip()[:120]))
# prove the name really is there, so the conflict is real and not assumed
rc, out, _ = psql("SELECT n.nspname||'.'||c.relname FROM pg_class c "
                  "JOIN pg_namespace n ON n.oid=c.relnamespace WHERE c.relname='%s';"
                  % TARGET_NAME)
print("  确认同名对象存在: %s" % out.strip())

before_conflict = chgis_table_count()
rc, out, err = entry("--dry-run")
report("冲突存在时跑入口（dry-run）", rc, out, err)
after_conflict = chgis_table_count()
print("  chgis 表数 前 %d 后 %d" % (before_conflict, after_conflict))

# also run it without dry-run: it must refuse before opening any transaction
rc2, out2, err2 = entry()
report("冲突存在时跑入口（真实模式）", rc2, out2, err2)
after_conflict2 = chgis_table_count()
print("  chgis 表数 前 %d 后 %d" % (before_conflict, after_conflict2))
built = after_conflict2 - before_conflict
print("  拒绝时新建的表数 = %d  %s" % (built, "OK 一张都没建" if built == 0 else "FAIL 有残留"))

# remove the planted object so later steps are not affected
rc, _, err = psql("DROP SCHEMA IF EXISTS %s CASCADE;" % TMP_SCHEMA)
print("  清理临时 schema rc=%d" % rc)
rc, out, _ = psql("SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace "
                  "WHERE c.relname='%s';" % TARGET_NAME)
print("  清理后同名对象数 = %s（应为 0）" % out.strip())

# ---------------------------------------------------------------- 负例 3：事务路径
print()
print("### 负例 3：事务路径 —— 中途注入失败，必须回滚到一张表都不剩")
before_txn = chgis_table_count()
print("  注入前 chgis 表数 = %d" % before_txn)
# first object loads, second is shortened so its row-count guard fires
second = sorted(o["table"] for o in WL)[1][-8:]
rc, out, err = entry("--inject-fail-at", second, "--limit", "3")
report("整批中途失败（在第 2 个对象注入）", rc, out, err)
# the entry itself rolls back on failure, so nothing is committed; the count below proves it
after_txn = chgis_table_count()
print("  chgis 表数 前 %d 后 %d  差值 %d" % (before_txn, after_txn, after_txn - before_txn))
# exact names only: a prefix match would count the protected table 9784b044, which shares the
# harvard prefix but is not part of this batch and must stay
vals = ",".join("('%s')" % o["table"] for o in WL)
rc, out2, _ = psql("WITH w(t) AS (VALUES %s) SELECT count(*) FROM w JOIN pg_class c "
                   "ON c.relname=w.t JOIN pg_namespace n ON n.oid=c.relnamespace "
                   "WHERE n.nspname='chgis' AND c.relkind='r';" % vals)
print("  chgis 里本批 72 个精确名的表数 = %s（必须为 0）" % out2.strip())
ok_txn = (after_txn == before_txn) and out2.strip() == "0"
print("  %s" % ("OK 回滚彻底，一张表都没留下" if ok_txn else "FAIL 有残留"))

# ---------------------------------------------------------------- 汇总
print()
print("=" * 68)
print("汇总")
print("=" * 68)
r1 = all(rc == 3 and refused for _, rc, refused, _ in results1)
print("负例 1 目标核验拒绝        : %s" % ("PASS" if r1 else "FAIL"))
for label, rc, refused, cnt in results1:
    print("    %-22s rc=%d refused=%s chgis表数=%d" % (label, rc, refused, cnt))
print("负例 2 冲突拒绝且不建表    : %s" % ("PASS" if (rc == 3 or rc2 == 3) and built == 0 else "FAIL"))
print("负例 3 中途失败全回滚      : %s" % ("PASS" if ok_txn else "FAIL"))
print()
final = chgis_table_count()
print("演练结束后 chgis 表数 = %d（演练前 %d）%s"
      % (final, before, "OK 未变" if final == before else "FAIL 变了"))
sys.exit(0 if (r1 and built == 0 and ok_txn and final == before) else 1)