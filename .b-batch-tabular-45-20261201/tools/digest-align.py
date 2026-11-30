r"""Find where SX068 sits in the payload versus the table, and why the digests disagreed.

The table puts SX068/浮山县 at physical position 177 while the payload has GD007 there,
yet both hold 2403 rows and the row multiset matched. Either SX068 occurs twice in the
payload, or the two sides compute their digest differently and the "multiset equal"
result came from a comparison that was not comparing the same thing.

Checking the payload for SX068 directly settles it.
"""
import subprocess

BASE = "/opt/mydocker/xiangrugu/data/var/b-batch/tabular-45-20261201/work/out"
T = "chinaw_master_beta_xls_u5f_1f56_f9b85183"
CONTAINER = "xrg-iso-tab45-pg"

with open(BASE + "/workbook-payloads/" + T + ".payload.tsv", "rb") as fh:
    lines = [l for l in fh.read().split(b"\n") if l]

print("payload rows total: %d" % len(lines))
hits = [(i + 1, l.split(b"\t")[0].decode()) for i, l in enumerate(lines)
        if l.split(b"\t")[0] == b"SX068"]
print("payload rows with c1 == SX068 : %s" % hits)

print("\npayload rows 1..3 and any row whose c1 is SX068, first 3 fields:")
for i in (1, 2, 3):
    f = lines[i - 1].split(b"\t")
    print("  %4d %-8r %-14r %-18r" % (i, f[0][:8], f[1].decode("utf-8", "replace")[:10],
                                      f[2].decode("utf-8", "replace")[:16]))
for r, _ in hits:
    f = lines[r - 1].split(b"\t")
    print("  %4d %-8r %-14r %-18r  <== SX068" % (r, f[0][:8],
                                                 f[1].decode("utf-8", "replace")[:10],
                                                 f[2].decode("utf-8", "replace")[:16]))

o = subprocess.run(["docker", "exec", "-i", CONTAINER, "psql", "-U", "postgres",
                    "-d", "xiangrugu", "-At", "-F", "|", "-c",
                    "SELECT loc::text||'|'||c1||'|'||c2 FROM "
                    "(SELECT ctid AS loc, c1, c2 FROM harv.%s) x "
                    "WHERE x.c1 IN ('SX068','GD007') ORDER BY x.loc" % T],
                   capture_output=True, text=True)
print("\ntable rows with c1 in (SX068, GD007), physical order:")
for ln in o.stdout.strip().splitlines():
    print("  " + ln)

print("\n--- is the payload's SX068 row near the start? compare first rows ---")
o2 = subprocess.run(["docker", "exec", "-i", CONTAINER, "psql", "-U", "postgres",
                     "-d", "xiangrugu", "-At", "-F", "|", "-c",
                     "SELECT loc::text||'|'||c1||'|'||c2 FROM "
                     "(SELECT ctid AS loc, c1, c2 FROM harv.%s) x ORDER BY x.loc LIMIT 5" % T],
                    capture_output=True, text=True)
print("  table physical first 5:")
for ln in o2.stdout.strip().splitlines():
    print("    " + ln)
print("  payload first 5:")
for i in range(5):
    f = lines[i].split(b"\t")
    print("    %-8r %-14r" % (f[0][:8], f[1].decode("utf-8", "replace")[:10]))
