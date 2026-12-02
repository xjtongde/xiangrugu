import json, importlib.util, subprocess

spec = importlib.util.spec_from_file_location('e', '/tmp/prod_entry_72.py')
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)

wl = sorted(json.load(open(m.NODE + '/_in/release-72-whitelist.json'))['objects'],
            key=lambda o: o['table'])[:2]
SUFS = [o['table'][-8:] for o in wl]


def psql_drill(sql):
    p = subprocess.run(["docker", "exec", "-i", "xrg-iso-spatial-pg", "psql",
                        "-U", "postgres", "-d", "xiangrugu_drill", "-X", "-q", "-t", "-A",
                        "-v", "ON_ERROR_STOP=1"], input=sql.encode(), capture_output=True)
    return p.returncode, p.stdout.decode(errors="replace"), p.stderr.decode(errors="replace")


def reset():
    return psql_drill("DROP SCHEMA IF EXISTS r72owner CASCADE; CREATE SCHEMA r72owner; "
                      "GRANT USAGE, CREATE ON SCHEMA r72owner TO other_owner; "
                      "GRANT USAGE, CREATE ON SCHEMA r72owner TO xiangrugu_loader;")


def run_sql(script, name):
    open('/tmp/%s.sql' % name, 'w').write(script)
    subprocess.run(["docker", "cp", '/tmp/%s.sql' % name,
                    "xrg-iso-spatial-pg:/tmp/%s.sql" % name], capture_output=True)
    return psql_drill(script)


def tables():
    return psql_drill("SELECT count(*) FROM pg_class WHERE relnamespace='r72owner'::regnamespace")[1].strip()


print("=" * 72)
print("OWNER 断言反例")
print("=" * 72)
print("结构事实: build_script 的 loader_role 同时决定")
print("  SET LOCAL ROLE <loader_role>          (实际建表角色)")
print("  OWNER 断言 IF own <> '<loader_role>'  (期望值)")
print("→ 正常调用里这条断言结构上永远为绿，必须让两者不同才能测出它会响。")
print()

# ---------- A：对照 ----------
reset()
scriptA, _ = m.build_script(wl, 'r72owner', limit=2, loader_role='xiangrugu_loader',
                            check_protected=False)
open('/tmp/ownerA.sql', 'w').write(scriptA)
subprocess.run(["docker", "cp", '/tmp/ownerA.sql', "xrg-iso-spatial-pg:/tmp/ownerA.sql"],
               capture_output=True)
rcA, outA, errA = psql_drill(scriptA)
tblA = tables()
print("【脚本 A 对照】实际=xiangrugu_loader 期望=xiangrugu_loader")
print("  rc=%d  建表数=%s  %s" % (rcA, tblA, "OK 通过" if rcA == 0 else "FAIL"))
if rcA != 0:
    for l in errA.splitlines()[:6]:
        if l.strip():
            print("    " + l[:200])

# ---------- B：反例 ----------
reset()
scriptB, _ = m.build_script(wl, 'r72owner', limit=2, loader_role='xiangrugu_loader',
                            check_protected=False)
assert scriptB.count('SET LOCAL ROLE xiangrugu_loader') == 1
scriptB = scriptB.replace('SET LOCAL ROLE xiangrugu_loader;', 'SET LOCAL ROLE other_owner;')
# 为了让执行真的走到第二道防线(OWNER)，把第一道(ROLE_MISMATCH)的期望也改成 other_owner。
# 这不是"改期望迁就实际"，是"跳过第一道，专测第二道"。
scriptB = scriptB.replace("IF current_user <> 'xiangrugu_loader' THEN RAISE EXCEPTION 'ROLE_MISMATCH",
                          "IF current_user <> 'other_owner' THEN RAISE EXCEPTION 'ROLE_MISMATCH")
# OWNER 期望保持 xiangrugu_loader 不动
assert "expected xiangrugu_loader got" in scriptB, "OWNER 期望值被动了"
open('/tmp/ownerB.sql', 'w').write(scriptB)
subprocess.run(["docker", "cp", '/tmp/ownerB.sql', "xrg-iso-spatial-pg:/tmp/ownerB.sql"],
               capture_output=True)
rcB, outB, errB = psql_drill(scriptB)
tblB = tables()
print()
print("【脚本 B 反例】实际=other_owner 期望=xiangrugu_loader")
print("  rc=%d  回滚后建表数=%s" % (rcB, tblB))
print("  --- stderr ---")
for l in errB.splitlines():
    if l.strip():
        print("    " + l[:230])

print()
print("=" * 72)
print("判定")
print("=" * 72)
for tag in ('ROLE_MISMATCH', 'OWNER', 'GEOMTYPE', 'DIMS', 'ROWMISMATCH', 'NULLGEOM'):
    print("  stderr 含 %-13s : %s" % (tag, tag in errB))
ok = (rcA == 0 and 'OWNER' in errB and 'ROLE_MISMATCH' not in errB
      and 'GEOMTYPE' not in errB and 'ROWMISMATCH' not in errB and 'NULLGEOM' not in errB
      and tblB == '0' and rcB != 0)
print()
print("  A 通过 / B 精确报 OWNER / B 未被其它断言先拦 / B 零残留")
print("  OWNER 断言反例: %s" % ("PASS" if ok else "FAIL"))
