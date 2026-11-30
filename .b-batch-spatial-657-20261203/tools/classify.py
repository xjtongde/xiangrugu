"""Classify the tables already in the instance against the frozen contract.

Reads catalog-level facts only - existence, row count, geometry null count - because those
decide whether a table can be reused without touching attribute values. A row count that
disagrees with the contract, or a null-geometry count that disagrees with what the source
itself contains, means the table does not correspond to its object.

All objects are asked in one statement: a per-object query would be 657 round trips for a
result that is one table. The UNION ALL is built from contract names only, so nothing in it
comes from the database.
"""
import json, subprocess, os

CONTRACT = os.environ.get("XG_CONTRACT", "/work/contract-657.json")
OUT = os.environ.get("XG_OUT", "/work/out")
PG = "xrg-iso-spatial-pg"
DB = "xiangrugu"

contract = json.load(open(CONTRACT))

EXPECT_NULL = {}
for src in (os.environ.get("XG_NULLS", "/work/out/null-rows.json"),):
    try:
        n = json.load(open(src))
        for x in n["null_shape"] + n["empty_parts"]:
            EXPECT_NULL[x["table"]] = EXPECT_NULL.get(x["table"], 0) + 1
    except Exception:
        pass


def psql(sql):
    r = subprocess.run(
        ["docker", "exec", "-i", PG, "psql", "-U", "postgres", "-d", DB,
         "-X", "-q", "-t", "-A", "-F", "|", "-v", "ON_ERROR_STOP=1"],
        input=sql.encode(), capture_output=True)
    return r.stdout.decode(), r.stderr.decode(), r.returncode


# which contract tables are present at all
q1 = ("SELECT table_name FROM information_schema.tables "
      "WHERE table_schema='public' AND table_name LIKE 'harvard%';")
out, err, rc = psql(q1 + "\n")
if rc != 0:
    raise SystemExit("catalog query failed: %s" % err[:400])
present = set(x for x in out.splitlines() if x.strip())

# row and geometry counts, one statement, only for tables that exist
parts = []
for o in contract:
    t = o["table"]
    if t not in present:
        continue
    parts.append("SELECT '%s' AS t, count(*) AS n, count(sg_geom) AS g FROM \"%s\"" % (t, t))
counts = {}
CH = 120
for i in range(0, len(parts), CH):
    chunk = parts[i:i + CH]
    out, err, rc = psql(" UNION ALL ".join(chunk) + ";\n")
    if rc != 0:
        raise SystemExit("count query failed at chunk %d: %s" % (i, err[:400]))
    for line in out.splitlines():
        if not line.strip():
            continue
        t, n, g = line.split("|")
        counts[t] = (int(n), int(g))

rows = []
for o in contract:
    t = o["table"]
    exp_null = EXPECT_NULL.get(t, 0)
    if t not in present:
        rows.append({"table": t, "status": "FAIL_MISSING", "records": o["records"],
                     "geom_type": o["target_geom_type"]})
        continue
    n, g = counts[t]
    rec = {"table": t, "records": o["records"], "rows": n,
           "geom_nonnull": g, "expected_null_geoms": exp_null,
           "geom_type": o["target_geom_type"]}
    if n != o["records"]:
        rec["status"] = "FAIL_ROWS"
    elif n - g != exp_null:
        rec["status"] = "FAIL_GEOMCOUNT"
    else:
        rec["status"] = "PASS_CATALOG"
    rows.append(rec)

json.dump(rows, open(os.path.join(OUT, "classify.json"), "w"), ensure_ascii=False, indent=1)

import collections
c = collections.Counter(r["status"] for r in rows)
for k in ("PASS_CATALOG", "FAIL_ROWS", "FAIL_GEOMCOUNT", "FAIL_MISSING"):
    print("%-16s %d" % (k, c.get(k, 0)))
print("TOTAL           ", len(rows))
print()
for r in rows:
    if r["status"] not in ("PASS_CATALOG",):
        print("  %-14s %-16s rows=%s rec=%s null=%s exp=%s"
              % (r["table"][-12:], r["status"], r.get("rows"), r["records"],
                 r.get("rows", 0) - r.get("geom_nonnull", 0) if "rows" in r else "-",
                 r.get("expected_null_geoms", "-")))
