r"""Is the mismatch a row-order difference or a content difference?

The comparison reported 97,152 mismatched cells in one table but zero in the other,
and the first mismatch was whole-row (every column differed at once). That pattern means
the two sequences are ordered differently, not that values are wrong - the same check
applied to an unordered comparison settles which.

If sorted comparison agrees exactly, the table holds the same values as the payload and
the only difference is physical order, which for a loaded table is not a defect unless
something downstream depends on it.
"""
import json
import subprocess
from collections import Counter

CONTAINER = "xrg-iso-tab45-pg"
BASE = "/opt/mydocker/xiangrugu/data/var/b-batch/tabular-45-20261201/work/out"
BS = chr(92)

TABLES = [
    ("chinaw_master_beta_xls_u5f_1f56_f9b85183", 159),
    ("thdl_admareas_rev022401_xls_u5f_022a_b8028baf", 21),
]


def psql(sql):
    o = subprocess.run(["docker", "exec", "-i", CONTAINER, "psql", "-U", "postgres",
                        "-d", "xiangrugu", "-At", "-c", sql],
                       capture_output=True, text=True)
    if o.returncode != 0:
        raise RuntimeError(o.stderr.strip()[:300])
    return o.stdout


def payload_rows(path):
    out = []
    with open(path, "rb") as fh:
        for line in fh:
            raw = line.rstrip(b"\n").split(b"\t")
            row = []
            for f in raw:
                if f == (BS + "N").encode():
                    row.append(None)
                    continue
                s = f.decode("utf-8", "replace")
                buf, i = [], 0
                while i < len(s):
                    ch = s[i]
                    if ch == BS and i + 1 < len(s):
                        nx = s[i + 1]
                        buf.append({"t": "\t", "n": "\n", "r": "\r", BS: BS}.get(nx, nx))
                        i += 2
                    else:
                        buf.append(ch)
                        i += 1
                row.append("".join(buf))
            out.append(tuple(row))
    return out


for table, ncols in TABLES:
    print("=" * 70)
    print(table)
    print("=" * 70)
    path = BASE + "/workbook-payloads/" + table + ".payload.tsv"
    want = payload_rows(path)

    # whole-row digest from the database, in physical order
    cols = "||E'\\x1f'||".join("COALESCE(quote_nullable(c%d),'<NULL>')" % i
                              for i in range(1, ncols + 1))
    db = psql("SELECT md5(%s) FROM (SELECT row_number() OVER () rn, * FROM harv.%s) s "
              "ORDER BY rn" % (cols, table)).split()
    import hashlib
    want_dg = [hashlib.md5("\x1f".join("<NULL>" if v is None else "'" + v.replace("'", "''") + "'"
                                       for v in row).encode()).hexdigest()
               for row in want]
    print("  payload rows=%d  table rows=%d" % (len(want_dg), len(db)))
    print("  ordered equal      : %s" % (want_dg == db))
    print("  multiset equal     : %s" % (Counter(want_dg) == Counter(db)))
    print("  distinct in payload: %d   distinct in table: %d"
          % (len(set(want_dg)), len(set(db))))
    if Counter(want_dg) != Counter(db):
        onlyp = Counter(want_dg) - Counter(db)
        onlyt = Counter(db) - Counter(want_dg)
        print("  rows only in payload: %d   rows only in table: %d"
              % (sum(onlyp.values()), sum(onlyt.values())))

    # where does the order start to diverge
    if want_dg != db:
        for i in range(min(len(want_dg), len(db))):
            if want_dg[i] != db[i]:
                print("  first divergence at row %d" % (i + 1))
                break
        # the payload's physical order vs a sorted order: does the table look sorted?
        print("  table first 3 row digests : %s" % db[:3])
        print("  payload first 3 row digests: %s" % want_dg[:3])
        print("  table sorted == table? : %s" % (sorted(db) == db))
        print("  payload sorted == payload? : %s" % (sorted(want_dg) == want_dg))
    print()
