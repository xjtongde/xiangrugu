#!/usr/bin/env python3
"""Prove the load is one transaction, with the failure injected at the row-count check.

The first object loads fully inside the open transaction; the second loads a truncated
payload so its row count is wrong and the guard raises. If the first table survives, the
load is not atomic and the success path would never have shown it.
"""
import json
import os
import subprocess

NT = "/opt/mydocker/xiangrugu/data/var/b-batch/spatial-657-20261203"
SC = "r72fail"
A, B = "885c243c", "c41678da"
WL = {o["table"][-8:]: o for o in json.load(open("/tmp/release-72-whitelist.json"))["objects"]}


def psql(sql):
    p = subprocess.run(["docker", "exec", "-i", "xrg-iso-spatial-pg", "psql", "-U", "postgres",
                        "-d", "xiangrugu", "-X", "-q", "-t", "-A", "-v", "ON_ERROR_STOP=1"],
                       input=sql.encode(), capture_output=True)
    return p.returncode, p.stdout.decode(errors="replace"), p.stderr.decode(errors="replace")


def cols(suf):
    t = open(os.path.join(NT, "work", "p72", suf, "copy.sql")).read()
    return t[t.index("(") + 1:t.index(")")]


print("=== 准备 schema %s ===" % SC)
psql("DROP SCHEMA IF EXISTS %s CASCADE;\nCREATE SCHEMA %s;\n" % (SC, SC))
rc, out, err = psql("SELECT count(*) FROM pg_class c JOIN pg_namespace n "
                    "ON n.oid=c.relnamespace WHERE n.nspname='%s' AND c.relkind='r';" % SC)
print("装载前 %s 表数 = %s" % (SC, out.strip()))

for s in (A, B):
    for f, d in (("ddl.sql", "/tmp/f_%s_ddl.sql"), ("post.sql", "/tmp/f_%s_post.sql")):
        subprocess.run(["docker", "cp", os.path.join(NT, "work", "p72", s, f),
                        "xrg-iso-spatial-pg:" + d % s], capture_output=True)
    # truncate B's payload to one row so its row-count guard must fire
    raw = open(os.path.join(NT, "work", "p72", s, "copy.tsv"), "rb").read()
    if s == B:
        raw = raw.split(b"\n")[0] + b"\n"
    open("/tmp/f_%s.tsv" % s, "wb").write(raw)
    subprocess.run(["docker", "cp", "/tmp/f_%s.tsv" % s,
                    "xrg-iso-spatial-pg:/tmp/f_%s.tsv" % s], capture_output=True)

script = """SET search_path TO {sc}, public;
BEGIN;
\\i /tmp/f_{A}_ddl.sql
\\copy {TA} ({CA}) FROM '/tmp/f_{A}.tsv' WITH (FORMAT text, DELIMITER E'\\x1f')
\\i /tmp/f_{A}_post.sql
SELECT 'A_rows_in_txn=' || count(*) FROM {TA};
\\i /tmp/f_{B}_ddl.sql
\\copy {TB} ({CB}) FROM '/tmp/f_{B}.tsv' WITH (FORMAT text, DELIMITER E'\\x1f')
\\i /tmp/f_{B}_post.sql
SELECT 'B_rows_in_txn=' || count(*) FROM {TB};
DO $$ DECLARE n bigint; BEGIN
  SELECT count(*) INTO n FROM {TB};
  IF n <> 5 THEN RAISE EXCEPTION 'ROWMISMATCH B: got % expected 5', n; END IF;
END $$;
COMMIT;
""".format(sc=SC, A=A, B=B, TA=WL[A]["table"], TB=WL[B]["table"], CA=cols(A), CB=cols(B))

print("\n=== 单事务：A 装 7 行成功，B 截断为 1 行（期望 5），行数校验抛异常 ===")
rc, out, err = psql(script)
print("退出码 rc=%d" % rc)
print("--- 原始输出 ---")
for l in (out + err).splitlines():
    if l.strip():
        print("  " + l)

rc2, out2, _ = psql("SELECT count(*) FROM pg_class c JOIN pg_namespace n "
                    "ON n.oid=c.relnamespace WHERE n.nspname='%s' AND c.relkind='r';" % SC)
n = out2.strip()
print("\n=== 装载后 %s 表数 = %s ===" % (SC, n))
print("  ✅ 单事务成立：A 在事务内已有 7 行，回滚后整张表不存在" if n == "0"
      else "  ❌ 单事务不成立：残留 %s 张表" % n)
rc3, out3, _ = psql("SELECT right(relname,8) FROM pg_class c JOIN pg_namespace n "
                    "ON n.oid=c.relnamespace WHERE n.nspname='%s' AND c.relkind='r';" % SC)
if out3.strip():
    print("  残留表:", out3.strip().replace("\n", ","))
psql("DROP SCHEMA IF EXISTS %s CASCADE;" % SC)
print("\n清理 rc=%d" % rc3)
