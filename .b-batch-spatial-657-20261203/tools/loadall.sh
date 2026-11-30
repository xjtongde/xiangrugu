#!/bin/bash
# Load the whole candidate set, one object at a time.
#
# Objects that fail are recorded and skipped rather than fixed in place: a per-object failure
# in one file says nothing about the other 656, and changing the shared loader to get past it
# risks changing the outcome for everything already loaded. The failure list is the output
# that matters when something goes wrong.
set -u
NT="$1"
OUT="$NT/work/out"
FAILED="$OUT/failed.txt"
DONE="$OUT/loaded.txt"
: > "$FAILED"; : > "$DONE"

cd "$NT/work" || exit 1
python3 - "$NT" <<'PY'
import json, subprocess, sys, os
nt = sys.argv[1]
contract = json.load(open(os.path.join(nt, "work", "contract-657.json")))
contract.sort(key=lambda x: x["records"])
out = os.path.join(nt, "work", "out")
failed = os.path.join(out, "failed.txt")
done = os.path.join(out, "loaded.txt")

with open(failed, "a") as ff, open(done, "a") as df:
    for i, o in enumerate(contract, 1):
        t = o["table"]
        suf = t[-12:]
        r = subprocess.run(["bash", os.path.join(nt, "work", "loadone.sh"), nt, suf],
                           capture_output=True, text=True)
        ok = r.returncode == 0 and "ERROR" not in r.stdout and "ERROR" not in r.stderr
        line = "%-4d %-14s %-24s rec=%s %s" % (i, suf, o["target_geom_type"],
                                               o["records"], "OK" if ok else "FAIL")
        print(line, flush=True)
        (df if ok else ff).write(line + "\n")
        if not ok:
            (df if ok else ff).flush()
            with open(os.path.join(out, "fail-%s.log" % suf), "w") as lg:
                lg.write(r.stdout + "\n---STDERR---\n" + r.stderr)
PY
echo "=== 完成: $(wc -l < "$DONE") 成功 / $(wc -l < "$FAILED") 失败 ==="
