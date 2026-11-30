r"""Print payload row 177 next to physical row 177 and find where it actually landed.

The physical order matches the payload for 176 rows and then parts company, while the
row multiset is identical. Locating payload row 177 inside the table says whether one
row was written out of place or whether everything from there on is permuted.
"""
import hashlib
import subprocess

CONTAINER = "xrg-iso-tab45-pg"
BASE = "/opt/mydocker/xiangrugu/data/var/b-batch/tabular-45-20261201/work/out"
BS = chr(92)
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
    plines = [l for l in fh.read().split(b"\n") if l]

for i in (174, 175, 176, 177, 178):
    f = plines[i - 1].split(b"\t")
    print("  payload row %d: c1=%-8r c2=%-12r" % (i, f[0][:8], f[1].decode("utf-8", "replace")[:10]))

q = ("SELECT loc::text||'|'||c1||'|'||c2 FROM "
     "(SELECT ctid AS loc, c1, c2 FROM harv.%s) x ORDER BY x.loc "
     "OFFSET 173 LIMIT 8" % T)
print("\n  table physical rows 174..181:")
for ln in psql(q).strip().splitlines():
    print("    " + ln)

# where did the payload's row 177 (GD007 / Jieyang Xian) end up?
q2 = ("SELECT loc::text FROM (SELECT ctid AS loc, c1 FROM harv.%s) x "
      "WHERE x.c1='GD007'" % T)
print("\n  physical location of c1='GD007' (payload row 177): %s" % psql(q2).strip())

# payload rows 176-178 land at which physical positions?
q3 = ("SELECT loc::text||'='||c1 FROM (SELECT ctid AS loc, c1 FROM harv.%s) x "
      "WHERE x.c1 IN ('GD006','GD007','GD008') ORDER BY x.loc" % T)
print("\n  physical order of GD006/GD007/GD008:")
for ln in psql(q3).strip().splitlines():
    print("    " + ln)

print("\n  payload order of those three: GD006(row176) GD007(row177) GD008(row178)")
