#!/usr/bin/env python3
"""Generate payloads for the 133-object batch through the same loader used by the 72."""
import json, os, subprocess, sys, time

NT = "/opt/mydocker/xiangrugu/data/var/b-batch/spatial-657-20261203"
IMG = "xiangrugu:runtime-spatial-mapinfo-20261120-a"
data = json.load(open(NT + "/_in/batch-133-whitelist.json"))
objs = sorted(data["objects"], key=lambda o: o["table"])
only = sys.argv[1:] if len(sys.argv) > 1 else None
if only:
    objs = [o for o in objs if o["table"][-8:] in only]

t0 = time.time()
ok = fail = 0
rows_total = 0
os.makedirs(NT + "/work/p133", exist_ok=True)
log = []
for i, o in enumerate(objs, 1):
    suf = o["table"][-8:]
    w = os.path.join(NT, "work", "p133", suf)
    os.makedirs(w, exist_ok=True)
    p = subprocess.run([
        "docker", "run", "--rm", "-i", "--network", "none", "--memory", "6g",
        "-e", "XG_REPO=/work/repo", "-e", "XG_CONTRACT=/work/contract-657.json",
        "-e", "XG_OUT=/work/p133/" + suf, "-e", "PYTHONPATH=/work/tools:/work/repo",
        "-v", "/mnt/wd61workmetadata/usedata:/mnt/wd61workmetadata/usedata:ro",
        "-v", NT + "/work:/work", IMG,
        "python3", "/work/tools/load.py", suf],
        capture_output=True, text=True, stdin=subprocess.DEVNULL)
    if p.returncode == 0 and os.path.exists(os.path.join(w, "copy.tsv")):
        n = sum(1 for _ in open(os.path.join(w, "copy.tsv"), "rb"))
        rows_total += n
        ok += 1
        log.append("%s rc=0 rows=%d OK" % (suf, n))
    else:
        fail += 1
        msg = (p.stderr or p.stdout or "")[-200:].replace("\n", " ")
        log.append("%s rc=%d FAIL %s" % (suf, p.returncode, msg))
    if i % 10 == 0:
        el = time.time() - t0
        print("  %d/%d  ok=%d fail=%d  %.1fs  %.0f 行/s" % (i, len(objs), ok, fail, el, rows_total / max(el, 1e-9)))
        sys.stdout.flush()

el = time.time() - t0
open(NT + "/work/p133-gen.log", "w").write("\n".join(log) + "\n")
print()
print("总计 %d  成功 %d  失败 %d  记录 %d  耗时 %.1fs  %.0f 行/s"
      % (len(objs), ok, fail, rows_total, el, rows_total / max(el, 1e-9)))
if fail:
    print("失败明细:")
    for l in log:
        if "FAIL" in l:
            print("  " + l)
