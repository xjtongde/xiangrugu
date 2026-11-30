r"""Locate the 41,376 value in each loaded table and confirm it is one field.

The value is quoted in the source because it contains the delimiter, so a parse that
ignores quotes splits it into "41 and 376". After loading, the only acceptable outcome is
a single column whose own text is exactly 41,376. This searches every column rather than
assuming a position, because the tables have different column layouts and a hardcoded
column would miss the value in most of them.
"""
import subprocess

CONTAINER = "xrg-iso-tab45-pg"

TABLES = [
    ("v3_ts_cnty_pts_gb_txt_d2cda36a_6e6d7b4b", 24),
    ("v4_1911_twn_pts_gbk_txt_u5f_2927_f1d47118", 30),
    ("v4_1911_twn_pts_txt_u5f_657b_39e8ffc5", 29),
    ("v4_time_cnty_pts_gbk_txt_dda42ad6_9b27ac84", 25),
    ("v4_time_cnty_pts_txt_u5f_8096_ecca25ba", 23),
]


def q(sql):
    o = subprocess.run(["docker", "exec", "-i", CONTAINER, "psql", "-U", "postgres",
                        "-d", "xiangrugu", "-At", "-F", "|", "-c", sql],
                       capture_output=True, text=True)
    return o.stdout.strip() if o.returncode == 0 else "ERR " + o.stderr.strip()[:200]


for table, ncols in TABLES:
    print("=== %s ===" % table)
    found = []
    for c in range(1, ncols + 1):
        n = q("SELECT count(*) FROM harv.%s WHERE c%d = '41,376'" % (table, c))
        if n and n != "0":
            found.append((c, int(n)))
    print("  columns whose value is exactly '41,376': %s" % found)

    # the split-apart form, which is what a wrong parse would leave behind
    bad = []
    for c in range(1, ncols):
        n = q("SELECT count(*) FROM harv.%s WHERE c%d = '41' AND c%d LIKE '376%%'"
              % (table, c, c + 1))
        if n and n != "0":
            bad.append((c, int(n)))
    print("  adjacent '41' + '376...' pairs (a split value would appear here): %s"
          % (bad if bad else "none"))

    if found:
        c, n = found[0]
        sample = q("SELECT c1||' / '||c%d FROM harv.%s WHERE c%d = '41,376' LIMIT 2"
                   % (c, table, c))
        print("  sample rows: %s" % sample.replace("\n", " ; ")[:160])
    print()
