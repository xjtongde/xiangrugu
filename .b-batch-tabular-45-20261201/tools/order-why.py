r"""Why does physical order diverge at row 177 when the row multiset is identical?

Identical multiset plus a divergence at one specific row suggests either a duplicate or
near-duplicate that COPY placed differently, or a page boundary. Printing the payload's
rows 174-180 and the table's first column alongside their ctid locations shows whether a
row moved, was duplicated, or whether the divergence is an artifact of a repeated value
whose position is ambiguous.

Row 177 is also checked for being a duplicate of an earlier row: with distinct digests
reported (2403 distinct of 2403) that should not happen, but confirming it rules out
ambiguity as the explanation.
"""
import hashlib
import subprocess

CONTAINER = "xrg-iso-tab45-pg"
BASE = "/opt/mydocker/xiangrugu/data/var/b-batch/tabular-45-20261201/work/out"
BS = chr(92)
T = "chinaw_master_beta_xls_u5f_1f56_f9b85183"
NCOLS = 159

with open(BASE + "/workbook-payloads/" + T + ".payload.tsv", "rb") as fh:
    lines = fh.read().split(b"\n")
    if lines and lines[-1] == b"":
        lines.pop()

print("--- payload rows 174..182, first 3 fields ---")
for i in range(173, 182):
    if i < len(lines):
        f = lines[i].split(b"\t")
        print("  payload row %4d : %-14r %-16r %-20r" %
              (i + 1, f[0][:12], f[1].decode("utf-8", "replace")[:10],
               f[2].decode("utf-8", "replace")[:16]))

print()
print("--- table rows at ctid 170..190, first 3 fields ---")
q = ("SELECT ctid::text, c1, c2, c3 FROM harv.%s "
     "WHERE ctid >= '(0,170)'::tid AND ctid <= '(0,190)'::tid ORDER BY ctid" % T)
o = subprocess.run(["docker", "exec", "-i", CONTAINER, "psql", "-U", "postgres",
                    "-d", "xiangrugu", "-At", "-F", "|", "-c", q],
                   capture_output=True, text=True)
for ln in o.stdout.strip().splitlines()[:22]:
    print("  " + ln[:110])

print()
print("--- is the payload's row 177 a duplicate of any earlier payload row? ---")
dg = [hashlib.md5(l).hexdigest() for l in lines]
print("  distinct payload digests: %d of %d" % (len(set(dg)), len(dg)))
seen = {}
dups = []
for i, d in enumerate(dg):
    if d in seen:
        dups.append((seen[d] + 1, i + 1))
    else:
        seen[d] = i
print("  duplicate payload rows: %d %s" % (len(dups), dups[:5]))

print()
print("--- where does ctid page change, by payload row index? ---")
q2 = ("SELECT ctid::text FROM harv.%s ORDER BY ctid" % T)
o2 = subprocess.run(["docker", "exec", "-i", CONTAINER, "psql", "-U", "postgres",
                     "-d", "xiangrugu", "-At", "-c", q2], capture_output=True, text=True)
ctids = o2.stdout.strip().splitlines()
prev = None
for idx, c in enumerate(ctids, 1):
    page = c.strip("()").split(",")[0]
    if prev is not None and page != prev:
        print("  page %s -> %s at physical row %d" % (prev, page, idx))
        if idx > 200:
            break
    prev = page
