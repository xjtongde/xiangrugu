r"""Redo the row-order comparison without the ORDER BY aliasing mistake.

The previous check wrote ORDER BY ctid while selecting ctid::text. Postgres resolves an
unqualified ORDER BY name against the output column list first, so it sorted the text
form of ctid, i.e. lexicographically: pages came out 1, 10, 100, 101, ..., 109, 11, 110.
That produced a permutation that looked like insertion did not follow the payload.

Here the physical location stays a tid all the way through the ORDER BY - ctid is not
cast in the sort key - and the payload comparison is done on that order.
"""
import hashlib
import subprocess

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


def payload_digests(path):
    out = []
    with open(path, "rb") as fh:
        for line in fh:
            vals = []
            for f in line.rstrip(b"\n").split(b"\t"):
                if f == (BS + "N").encode():
                    vals.append("<NULL>")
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
                v = "".join(buf)
                vals.append("'" + v.replace("'", "''") + "'")
            out.append(hashlib.md5("\x1f".join(vals).encode()).hexdigest())
    return out


for table, ncols in TABLES:
    print("=" * 72)
    print(table)
    print("=" * 72)
    cols = "||E'\\x1f'||".join("COALESCE(quote_nullable(c%d),'<NULL>')" % i
                              for i in range(1, ncols + 1))
    # sub-select so the sort key is the real tid, not a text alias
    q = ("SELECT md5(d) FROM (SELECT ctid AS loc, %s AS d FROM harv.%s) x "
         "ORDER BY x.loc" % (cols, table))
    by_ctid = psql(q).split()
    want = payload_digests(BASE + "/workbook-payloads/" + table + ".payload.tsv")
    print("  payload rows=%d  ctid-ordered rows=%d" % (len(want), len(by_ctid)))
    print("  payload order == physical order : %s" % (want == by_ctid))
    if want != by_ctid:
        for i in range(min(len(want), len(by_ctid))):
            if want[i] != by_ctid[i]:
                print("  first divergence at row %d" % (i + 1))
                break
    print()

    # page sequence, sorted properly this time
    q2 = ("SELECT loc::text FROM (SELECT ctid AS loc FROM harv.%s) x ORDER BY x.loc" % table)
    cts = psql(q2).split()
    prev = None
    changes = []
    for idx, c in enumerate(cts, 1):
        page = int(c.strip("()").split(",")[0])
        if prev is not None and page != prev:
            changes.append((idx, prev, page))
        prev = page
    print("  page transitions (first 6 of %d): %s" % (len(changes), changes[:6]))
    print("  pages monotonic: %s" % all(b > a for _, a, b in changes))
