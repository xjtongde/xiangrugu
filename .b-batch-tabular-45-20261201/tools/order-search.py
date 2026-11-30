r"""Characterise the permutation between payload order and physical order.

SX068 sits at payload position 1863 but physical position 177, so the load did not
preserve order. Two explanations remain: COPY streamed rows in a different order, or the
table has been rewritten by something. What distinguishes them is whether the physical
order corresponds to a sort on some column.

Testing candidate sort keys - c1 ascending is the obvious one - either reproduces the
physical order exactly or rules it out.
"""
import subprocess

CONTAINER = "xrg-iso-tab45-pg"
BASE = "/opt/mydocker/xiangrugu/data/var/b-batch/tabular-45-20261201/work/out"
T = "chinaw_master_beta_xls_u5f_1f56_f9b85183"
NC = 159


def psql(sql):
    o = subprocess.run(["docker", "exec", "-i", CONTAINER, "psql", "-U", "postgres",
                        "-d", "xiangrugu", "-At", "-F", "|", "-c", sql],
                       capture_output=True, text=True)
    if o.returncode != 0:
        raise RuntimeError(o.stderr.strip()[:300])
    return o.stdout


with open(BASE + "/workbook-payloads/" + T + ".payload.tsv", "rb") as fh:
    plines = [l.decode("utf-8", "replace").split("\t") for l in fh.read().split(b"\n") if l]

phys_c1 = psql("SELECT c1 FROM (SELECT ctid AS loc, c1 FROM harv.%s) x ORDER BY x.loc" % T).splitlines()
pay_c1 = [r[0].strip('"') for r in plines]
print("physical c1 count=%d payload c1 count=%d" % (len(phys_c1), len(pay_c1)))
print("physical c1 sorted ascending == physical? %s" % (phys_c1 == sorted(phys_c1)))
print("payload  c1 sorted ascending == payload ? %s" % (pay_c1 == sorted(pay_c1)))
print()
print("physical first 12: %s" % phys_c1[:12])
print("payload  first 12: %s" % pay_c1[:12])
print()
# does physical order equal payload order sorted by c1?
print("physical == sorted(payload c1)? %s" % (phys_c1 == sorted(pay_c1)))
print()
# collation matters: try C collation ordering via SQL sort
sorted_sql = psql("SELECT c1 FROM (SELECT c1 FROM harv.%s) x ORDER BY x.c1" % T).splitlines()
print("SQL ORDER BY c1 first 12: %s" % sorted_sql[:12])
print("physical == SQL ORDER BY c1? %s" % (phys_c1 == sorted_sql))
print()
print("positions of some keys in each sequence:")
for k in ["AH001", "SX068", "GD007", "ZJ001"]:
    p1 = pay_c1.index(k) + 1 if k in pay_c1 else None
    p2 = phys_c1.index(k) + 1 if k in phys_c1 else None
    print("  %-8s payload=%-6s physical=%-6s" % (k, p1, p2))
