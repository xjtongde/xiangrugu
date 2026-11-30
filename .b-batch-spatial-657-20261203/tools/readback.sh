#!/bin/bash
# Read the loaded batch back and check the properties that decide whether the load is sound.
#
# The checks are written as one query per concern over all tables rather than per table, so
# a NULL geometry or an invalid polygon anywhere in the set shows up in a single total. A
# total that disagrees with the source count is the signal that matters; per-table numbers
# are there to locate it once the total is wrong.
set -u
NT="$1"
echo "=== 1. 表数与总行数 ==="
docker exec xrg-iso-spatial-pg psql -U postgres -d xiangrugu -X -q -t -A -c "
SELECT 'tables=' || count(*) FROM information_schema.tables
WHERE table_schema='public' AND table_name LIKE 'harvard%';"

echo "=== 2. sg_geom IS NULL 总数（期望 65）==="
python3 - "$NT" <<'PY'
import json, subprocess, sys, os
nt = sys.argv[1]
contract = json.load(open(os.path.join(nt, "work", "contract-657.json")))
parts = []
for o in contract:
    parts.append("SELECT count(*) FROM %s WHERE sg_geom IS NULL" % o["table"])
sql = "SELECT (%s);\n" % " + ".join(parts)
p = subprocess.run(["docker", "exec", "-i", "xrg-iso-spatial-pg", "psql",
                    "-U", "postgres", "-d", "xiangrugu", "-X", "-q", "-t", "-A"],
                   input=sql.encode(), capture_output=True)
print("null_geom_total=" + p.stdout.decode().strip())
if p.returncode:
    print("ERROR:", p.stderr.decode()[:500])
PY

echo "=== 3. Polygon 对象 ST_IsValid / ST_Area 总查 ==="
python3 - "$NT" <<'PY'
import json, subprocess, sys, os
nt = sys.argv[1]
contract = json.load(open(os.path.join(nt, "work", "contract-657.json")))
polys = [o for o in contract if o["target_geom_type"] == "geometry(MultiPolygon)"]
parts = []
for o in polys:
    t = o["table"]
    parts.append(
        "SELECT '%s' AS t, count(*) FILTER (WHERE sg_geom IS NOT NULL"
        " AND NOT ST_IsValid(sg_geom)) AS invalid,"
        " count(*) FILTER (WHERE sg_geom IS NOT NULL"
        " AND ST_Area(sg_geom)=0) AS area0 FROM %s" % (t[-12:], t))
sql = " UNION ALL ".join(parts) + ";\n"
p = subprocess.run(["docker", "exec", "-i", "xrg-iso-spatial-pg", "psql",
                    "-U", "postgres", "-d", "xiangrugu", "-X", "-q", "-t", "-A", "-F", "|"],
                   input=sql.encode(), capture_output=True)
out = p.stdout.decode()
if p.returncode:
    print("ERROR:", p.stderr.decode()[:800])
else:
    inv = a0 = 0
    bad = []
    for line in out.splitlines():
        if not line.strip():
            continue
        t, i, z = line.split("|")
        inv += int(i); a0 += int(z)
        if int(i) or int(z):
            bad.append((t, i, z))
    print("polygon_objects=%d invalid_total=%d area0_total=%d" % (len(polys), inv, a0))
    for b in bad[:20]:
        print("  BAD", b)
PY

echo "=== 4. 总记录数 ==="
python3 - "$NT" <<'PY'
import json, subprocess, sys, os
nt = sys.argv[1]
contract = json.load(open(os.path.join(nt, "work", "contract-657.json")))
parts = ["SELECT count(*) FROM %s" % o["table"] for o in contract]
sql = "SELECT (%s);\n" % " + ".join(parts)
p = subprocess.run(["docker", "exec", "-i", "xrg-iso-spatial-pg", "psql",
                    "-U", "postgres", "-d", "xiangrugu", "-X", "-q", "-t", "-A"],
                   input=sql.encode(), capture_output=True)
print("rows_total=" + p.stdout.decode().strip() + "  expected=1465467")
PY
