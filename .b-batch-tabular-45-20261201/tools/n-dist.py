r"""Where do the N values actually sit, in the payload and in the table?

The cell-level comparison reported no changed cells while the aggregate showed 2,709
nulls turning into 2,709 N values. Those two cannot both be right, so before trusting
either the storage is queried directly: per-column N counts from the database, and the
first few N positions read straight out of the payload. If the two disagree, the
comparison harness is wrong rather than the load.
"""
import subprocess

CONTAINER = "xrg-iso-tab45-pg"
BASE = "/opt/mydocker/xiangrugu/data/var/b-batch/tabular-45-20261201/work/out"

TABLES = [
    ("chinaw_master_beta_xls_u5f_1f56_f9b85183", 159),
    ("thdl_admareas_rev022401_xls_u5f_022a_b8028baf", 21),
]


def q(sql):
    o = subprocess.run(["docker", "exec", "-i", CONTAINER, "psql", "-U", "postgres",
                        "-d", "xiangrugu", "-At", "-F", "|", "-c", sql],
                       capture_output=True, text=True)
    return o.stdout.strip() if o.returncode == 0 else "ERR " + o.stderr.strip()[:200]


for table, ncols in TABLES:
    print("=" * 70)
    print(table)
    print("=" * 70)
    parts = ["sum(CASE WHEN c%d = 'N' THEN 1 ELSE 0 END)" % i for i in range(1, ncols + 1)]
    row = q("SELECT %s FROM harv.%s" % ("||','||".join(parts), table))
    counts = [int(x) for x in row.split(",")] if not row.startswith("ERR") else []
    print("  DB total N = %d" % sum(counts))
    print("  DB columns with N: %s" % [(i + 1, n) for i, n in enumerate(counts) if n])

    path = BASE + "/workbook-payloads/" + table + ".payload.tsv"
    first = []
    colcount = {}
    with open(path, "rb") as fh:
        for r, line in enumerate(fh, 1):
            f = line.rstrip(b"\n").split(b"\t")
            for c, x in enumerate(f, 1):
                if x == b"N":
                    colcount[c] = colcount.get(c, 0) + 1
                    if len(first) < 4:
                        first.append((r, c))
    print("  payload total N = %d" % sum(colcount.values()))
    print("  payload columns with N: %s" % sorted(colcount.items()))
    print("  first payload N positions (row,col): %s" % first)

    for (r, c) in first:
        dbv = q("SELECT coalesce(quote_nullable(c%d),'<NULL>') FROM "
                "(SELECT row_number() OVER () rn, * FROM harv.%s) s WHERE rn=%d" % (c, table, r))
        print("    payload(%d,%d) = N   ->  DB(%d,%d) = %s" % (r, c, r, c, dbv))
    print()
