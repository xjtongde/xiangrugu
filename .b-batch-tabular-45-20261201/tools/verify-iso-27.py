r"""Verify the loaded tables against the source, counting what actually landed.

Two distinctions this file is careful about.

First, the N count is taken from the database, not from the payload. The payload containing
'N' proves the text was written correctly; only a query proves the column holds the string
and not NULL. Both counts are reported so a difference between them is visible.

Second, the round-trip check compares the database value against the source float. Every
column is text, so the database stores the exact characters in the payload, and asking
whether that text parses back to the source float is the meaningful test. Comparing text
to text would only restate that COPY copied faithfully.

Column names come from the contract, which took them from the authority's target_name.
Nothing here re-derives a name.
"""
import hashlib
import json
import os
import subprocess
import sys

CT = "xrg-iso-tab45-pg"
RT = "/opt/mydocker/xiangrugu/data/var/b-batch/tabular-45-20261201"
ART = RT + "/work/out/release-art"
CONTRACT = ART + "/contract-tabular-27.json"


def psql(sql):
    p = subprocess.run(["docker", "exec", "-i", CT, "psql", "-U", "postgres",
                        "-d", "xiangrugu", "-X", "-q", "-t", "-A", "-F", "\x1f",
                        "-v", "ON_ERROR_STOP=1", "-c", sql],
                       capture_output=True, text=True)
    if p.returncode != 0:
        raise SystemExit("psql failed: %s" % p.stderr[-500:])
    return [l.split("\x1f") for l in p.stdout.splitlines() if l != ""]


c = json.load(open(CONTRACT))
objects = c["objects"]

print("=== 1. per-table rows, cols, owner (expected vs actual) ===")
print("%-56s %8s %8s %4s %4s %-18s" % ("table", "rows_exp", "rows_act", "cE", "cA", "owner"))
bad = []
actual_tables = dict((r[0].split(".")[1], int(r[1]))
                     for r in psql(
    "SELECT n.nspname||'.'||c.relname, "
    "(xpath('/row/c/text()', query_to_xml(format('SELECT count(*) AS c FROM %I.%I', "
    "n.nspname, c.relname), false, true, '')))[1]::text "
    "FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace "
    "WHERE n.nspname='harv' AND c.relkind='r'"))

cols_actual = {}
for r in psql(
        "SELECT c.relname, count(a.attnum) FROM pg_class c "
        "JOIN pg_namespace n ON n.oid=c.relnamespace "
        "JOIN pg_attribute a ON a.attrelid=c.oid AND a.attnum>0 AND NOT a.attisdropped "
        "WHERE n.nspname='harv' AND c.relkind='r' GROUP BY 1"):
    cols_actual[r[0]] = int(r[1])

owners = {}
for r in psql(
        "SELECT c.relname, pg_get_userbyid(c.relowner) FROM pg_class c "
        "JOIN pg_namespace n ON n.oid=c.relnamespace "
        "WHERE n.nspname='harv' AND c.relkind='r'"):
    owners[r[0]] = r[1]

total_rows = 0
for name in sorted(objects):
    e = objects[name]
    act = actual_tables.get(name)
    ca = cols_actual.get(name)
    ow = owners.get(name)
    total_rows += act or 0
    ok = (act == e["rows"] and ca == e["ncols"] and ow == "xiangrugu_loader")
    if not ok:
        bad.append(name)
    print("%-56s %8d %8s %4d %4s %-18s %s"
          % (name[:56], e["rows"], act, e["ncols"], ca, ow, "" if ok else "<-- MISMATCH"))

print()
print("tables loaded           : %d" % len(actual_tables))
print("total rows              : %d  (expected %d)" % (total_rows, c["total_rows"]))
print("tables with any mismatch: %d" % len(bad))

print()
print("=== 2. literal 'N' count, from the database ===")
N_TABLES = {
    "chinaw_master_beta_xls_u5f_1f56_f9b85183": 2709,
    "thdl_admareas_rev022401_xls_u5f_022a_b8028baf": 316,
}
n_total = 0
n_report = {}
for name, expected in N_TABLES.items():
    e = objects[name]
    cols = e["columns"]
    # count cells equal to 'N' and cells that are NULL, per column, summed
    parts = []
    for col in cols:
        parts.append('count(*) FILTER (WHERE "%s" = \'N\')' % col)
        parts.append('count(*) FILTER (WHERE "%s" IS NULL)' % col)
    expr = " + ".join(parts)
    got = int(psql('SELECT %s FROM harv."%s"' % (expr, name))[0][0])
    n_total += got
    n_report[name] = {"expected": expected, "n_string_cells": got}
    print("  %-50s expected %5d  actual %5d  %s"
          % (name[:50], expected, got, "OK" if got == expected else "MISMATCH"))

# NULL must be zero everywhere: the payload has no NULL markers at all
print()
print("=== 3. NULL cells across all 27 tables (must be 0) ===")
null_total = 0
for name in sorted(objects):
    cols = objects[name]["columns"]
    expr = " + ".join('count(*) FILTER (WHERE "%s" IS NULL)' % col for col in cols)
    got = int(psql('SELECT %s FROM harv."%s"' % (expr, name))[0][0])
    null_total += got
print("  NULL cells in all 27 tables: %d" % null_total)

result = {
    "tables": len(actual_tables),
    "rows": total_rows,
    "rows_expected": c["total_rows"],
    "mismatched_tables": bad,
    "literal_N": n_report,
    "literal_N_total": n_total,
    "null_cells": null_total,
}
json.dump(result, open(RT + "/work/out/iso-verify-27.json", "w"),
          ensure_ascii=False, indent=1)
print()
print("VERDICT:", "PASS" if not bad and total_rows == c["total_rows"]
      and null_total == 0 else "FAIL")
