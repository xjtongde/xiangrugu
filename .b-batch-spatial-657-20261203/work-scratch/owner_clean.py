import json, importlib.util, subprocess

spec = importlib.util.spec_from_file_location('e', '/tmp/prod_entry_72.py')
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
wl = sorted(json.load(open(m.NODE + '/_in/release-72-whitelist.json'))['objects'],
            key=lambda o: o['table'])[:1]
T0 = wl[0]['table']; S0 = T0[-8:]; R0 = wl[0]['records']

def drill(sql):
    p = subprocess.run(["docker","exec","-i","xrg-iso-spatial-pg","psql","-U","postgres",
                        "-d","xiangrugu_drill","-X","-q","-t","-A","-v","ON_ERROR_STOP=1"],
                       input=sql.encode(), capture_output=True)
    return p.returncode, p.stdout.decode(errors="replace"), p.stderr.decode(errors="replace")

drill("DROP SCHEMA IF EXISTS r72owner CASCADE; CREATE SCHEMA r72owner; "
      "GRANT USAGE, CREATE ON SCHEMA r72owner TO other_owner; "
      "GRANT USAGE, CREATE ON SCHEMA r72owner TO xiangrugu_loader;")

# 只装 1 张表；不改任何 OWNER 期望值
script, _ = m.build_script(wl, 'r72owner', limit=1, loader_role='xiangrugu_loader',
                           check_protected=False)
script = script.replace('SET LOCAL ROLE xiangrugu_loader;', 'SET LOCAL ROLE other_owner;')
script = script.replace("IF current_user <> 'xiangrugu_loader' THEN RAISE EXCEPTION 'ROLE_MISMATCH",
                        "IF current_user <> 'other_owner' THEN RAISE EXCEPTION 'ROLE_MISMATCH")

# 断言：OWNER 期望值一个字都没动
assert ("IF own <> 'xiangrugu_loader' THEN RAISE EXCEPTION 'OWNER %s " % S0) in script, \
    "OWNER 期望值被改了 —— 这个版本不允许"
assert "'other_owner' THEN RAISE EXCEPTION 'OWNER" not in script, "OWNER 期望值被改了"

# 审计探针：插在 OWNER 断言之前，打印真实状态
probe = ("DO $$ DECLARE r bigint; a text; BEGIN "
         "r := (SELECT count(*) FROM r72owner.\"%s\"); "
         "a := (SELECT pg_get_userbyid(relowner) FROM pg_class "
         "WHERE oid='r72owner.\"%s\"'::regclass); "
         "RAISE NOTICE 'AUDIT table=%s rows=%% owner=%% current_user=%%', r, a, current_user; "
         "END $$;\n" % (T0, T0, S0))
idx = script.index("IF own <> 'xiangrugu_loader' THEN RAISE EXCEPTION 'OWNER %s " % S0)
# 找到该 DO 块的起始
start = script.rindex("DO $$ DECLARE n bigint; own text;", 0, idx)
script = script[:start] + probe + script[start:]

open('/tmp/ownerE.sql','w').write(script)
subprocess.run(["docker","cp","/tmp/ownerE.sql","xrg-iso-spatial-pg:/tmp/ownerE.sql"],
               capture_output=True)
rc, out, err = drill(script)
tbl = drill("SELECT count(*) FROM pg_class WHERE relnamespace='r72owner'::regnamespace")[1].strip()

print("=" * 72)
print("单表干净版：零期望值修改")
print("=" * 72)
print("构造:")
print("  build_script(wl[:1], 'r72owner', limit=1, loader_role='xiangrugu_loader')")
print("  只替换 SET LOCAL ROLE 目标 → other_owner")
print("  ROLE_MISMATCH 期望 → other_owner（跳过第一道防线专测第二道）")
print("  OWNER 断言期望 = xiangrugu_loader  ← 一个字都没改")
print()
print("  断言校验: OWNER 期望值未被修改 = True")
print()
print("  退出码 rc=%d   回滚后建表数=%s" % (rc, tbl))
print("  --- 原始输出 ---")
for l in err.splitlines():
    if l.strip():
        print("    " + l[:240])

ok = ('OWNER %s expected xiangrugu_loader' % S0 in err) and ('AUDIT' in err) \
     and ('rows=%d' % R0 in err) and ('owner=other_owner' in err) and tbl == '0'
print()
print("判定:")
print("  报 OWNER 错且期望为 xiangrugu_loader : %s" % (('OWNER %s expected xiangrugu_loader' % S0) in err))
print("  未被 ROLE_MISMATCH 先拦            : %s" % ('ROLE_MISMATCH' not in err))
print("  审计探针证明数据已装 %d 行          : %s" % (R0, ('rows=%d' % R0) in err))
print("  零残留                             : %s" % (tbl == '0'))
print()
print("结论: %s" % ("PASS —— 零期望值修改" if ok else "FAIL"))
