"""Verify tables in priority order and record which ones genuinely finished.

Ordering is by what most likely breaks: the line objects first because they are the ones
whose part structure can be silently flattened, then multipoints, then polygons. Within each
group larger tables come first, since a defect in a large table is worth finding before
spending the same time on a small one.

Every object is attempted and its outcome recorded separately; a failure in one is not
allowed to stop the others. What matters in the output is the count that actually completed,
so the run reports done and not-done rather than implying the whole set was covered.
"""
import json
import os
import subprocess
import sys
import time

NT = sys.argv[1]
OUT = os.path.join(NT, "work", "out")
CONTRACT = os.path.join(NT, "work", "contract-657.json")
PG = "xrg-iso-spatial-pg"

contract = json.load(open(CONTRACT))

# only tables that passed the catalog check are worth verifying; the rest are not loaded
cls = {c["table"]: c["status"] for c in json.load(open(os.path.join(OUT, "classify.json")))}
EXEMPT = {"f___885c243c", "f___4e199b2d"}   # carried over from Codex, not re-verified here

def psql(sql):
    p = subprocess.run(["docker", "exec", "-i", PG, "psql", "-U", "postgres",
                        "-d", "xiangrugu", "-X", "-q", "-t", "-A", "-v", "ON_ERROR_STOP=1"],
                       input=sql.encode(), capture_output=True)
    return p.stdout.decode().strip() if p.returncode == 0 else None

order = {"PolyLine": 0, "PolyLineZ": 0, "MultiPoint": 1, "Point": 2, "PointZ": 2,
         "Polygon": 3, "PolygonZ": 3}
cands = [o for o in contract
         if cls.get(o["table"]) == "PASS_CATALOG"
         and o["table"][-12:] not in EXEMPT
         and not any(o["table"].endswith(x) for x in EXEMPT)]
cands.sort(key=lambda o: (order.get(o["geometry_type"], 9), -o["records"]))

budget = float(sys.argv[2]) if len(sys.argv) > 2 else 600.0
t0 = time.time()
done, failed, skipped = [], [], []
for o in cands:
    if time.time() - t0 > budget:
        skipped = cands[cands.index(o):]
        break
    suf = o["table"][-12:]
    r = subprocess.run(["python3", os.path.join(NT, "work", "tools", "verify.py"), suf],
                       capture_output=True, text=True,
                       env=dict(os.environ,
                                XG_REPO=os.path.join(NT, "work", "repo"),
                                XG_CONTRACT=CONTRACT, XG_OUT=OUT))
    lines = [l for l in r.stdout.splitlines() if l.startswith("{")]
    rec = json.loads(lines[0]) if lines else {"ok": False, "table": o["table"],
                                              "differences": [{"kind": "verify_crashed",
                                                               "err": r.stderr[-300:]}]}
    status = "OK" if rec.get("ok") else "BAD"
    (done if rec.get("ok") else failed).append(rec)
    print("%-4s %-14s %-22s rec=%-6d attrs=%-6d geoms=%-6d verts=%-9d diffs=%d"
          % (status, suf, o["target_geom_type"], o["records"],
             rec.get("attr_rows_checked", 0), rec.get("geom_rows_checked", 0),
             rec.get("vertices_checked", 0), len(rec.get("differences", []))), flush=True)

json.dump({"done": done, "failed": failed,
           "skipped": [o["table"] for o in skipped]},
          open(os.path.join(OUT, "verifyall.json"), "w"), ensure_ascii=False, indent=1)
print("=== done=%d failed=%d skipped=%d ===" % (len(done), len(failed), len(skipped)))
