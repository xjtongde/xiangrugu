import json, importlib.util, subprocess

spec = importlib.util.spec_from_file_location('e', '/tmp/prod_entry_72.py')
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
wl = sorted(json.load(open(m.NODE + '/_in/release-72-whitelist.json'))['objects'],
            key=lambda o: o['table'])[:2]
S0, S1 = wl[0]['table'][-8:], wl[1]['table'][-8:]
T0, T1 = wl[0]['table'], wl[1]['table']
R0 = wl[0]['records']

def drill(sql):
    p = subprocess.run(["docker","exec","-i","xrg-iso-spatial-pg","psql","-U","postgres",
                        "-d","xiangrugu_drill","-X","-q","-t","-A","-v","ON_ERROR_STOP=1"],
                       input=sql.encode(), capture_output=True)
    return p.returncode, p.stdout.decode(errors="replace"), p.stderr.decode(errors="replace")

print("=" * 72)
print("审计探针：第 1 张表通过 OWNER 断言时的实际状态")
print("=" * 72)
drill("DROP SCHEMA IF EXISTS r72owner CASCADE; CREATE SCHEMA r72owner; "
      "GRANT USAGE, CREATE ON SCHEMA r72owner TO other_owner; "
      "GRANT USAGE, CREATE ON SCHEMA r72owner TO xiangrugu_loader;")

script, _ = m.build_script(wl, 'r72owner', limit=2, loader_role='xiangrugu_loader',
                           check_protected=False)
script = script.replace('SET LOCAL ROLE xiangrugu_loader;', 'SET LOCAL ROLE other_owner;')
script = script.replace("IF current_user <> 'xiangrugu_loader' THEN RAISE EXCEPTION 'ROLE_MISMATCH",
                        "IF current_user <> 'other_owner' THEN RAISE EXCEPTION 'ROLE_MISMATCH")
# 第 1 张表 OWNER 期望改成实际值 → 通过
script = script.replace("IF own <> 'xiangrugu_loader' THEN RAISE EXCEPTION 'OWNER %s " % S0,
                        "IF own <> 'other_owner' THEN RAISE EXCEPTION 'OWNER %s " % S0, 1)
# 在第 1 张表的 OWNER 断言之后插入审计探针（即紧邻第 2 张表的 OWNER 断言之前）
probe = ("DO $$ DECLARE r bigint; a text; BEGIN "
         "r := (SELECT count(*) FROM r72owner.\"%s\"); "
         "a := (SELECT pg_get_userbyid(relowner) FROM pg_class "
         "WHERE oid='r72owner.\"%s\"'::regclass); "
         "RAISE NOTICE 'AUDIT table=%s rows=%% owner=%% current_user=%%', r, a, current_user; "
         "END $$;\n" % (T0, T0, S0))
marker = "IF own <> 'xiangrugu_loader' THEN RAISE EXCEPTION 'OWNER %s " % S1
idx = script.index("DO $$ DECLARE n bigint; own text; gt text; dims int; nullg bigint; BEGIN SELECT pg_get_userbyid(relowner) INTO own FROM pg_class WHERE oid='r72owner.\"%s\"'" % T1)
script = script[:idx] + probe + script[idx:]

open('/tmp/ownerD.sql','w').write(script)
subprocess.run(["docker","cp","/tmp/ownerD.sql","xrg-iso-spatial-pg:/tmp/ownerD.sql"],
               capture_output=True)
rc, out, err = drill(script)
tbl = drill("SELECT count(*) FROM pg_class WHERE relnamespace='r72owner'::regnamespace")[1].strip()

print("脚本改造: 第1张表 OWNER 期望=other_owner（通过），第2张保持 xiangrugu_loader（失败）")
print("         并在两者之间插入审计探针，打印第1张表的实际行数/属主/当前角色")
print()
print("  退出码 rc=%d   回滚后建表数=%s" % (rc, tbl))
print("  --- 原始输出（stderr，含 NOTICE）---")
for l in err.splitlines():
    if l.strip():
        print("    " + l[:250])

ok = ('AUDIT' in err) and ('rows=%d' % R0 in err) and ('owner=other_owner' in err) \
     and ('OWNER %s expected xiangrugu_loader' % S1 in err) and (tbl == '0')
print()
print("=" * 72)
print("判定")
print("=" * 72)
print("  审计探针出现在输出中           : %s" % ('AUDIT' in err))
print("  第1张表当时已有 %d 行          : %s" % (R0, ('rows=%d' % R0) in err))
print("  第1张表属主 = other_owner      : %s" % ('owner=other_owner' in err))
print("  随后第2张表在 OWNER 处失败     : %s" % ('OWNER %s expected xiangrugu_loader' % S1 in err))
print("  零残留                         : %s" % (tbl == '0'))
print()
print("结论: %s" % ("PASS —— 断言执行时第1张表的数据已装入 %d 行、属主确为 other_owner，"
                    "OWNER 检查是在数据装好之后才做的" % R0 if ok else "FAIL"))
