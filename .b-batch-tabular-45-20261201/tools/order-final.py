r"""Settle the row-order question using ctid as the physical insertion order.

Both earlier comparisons used row_number() OVER () with no ORDER BY, which does not
promise insertion order - it reflects whatever order the scan happens to return. If the
table was rewritten, that order can differ from the payload without any row being wrong.

ctid is the physical location and, immediately after a COPY into an empty table with no
updates or deletes, follows insertion order. Comparing against ctid order therefore tests
the real question: were the rows written in payload order? It also confirms there are no
dead tuples, which is what would make ctid unreliable.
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


def payload_digests(path, ncols):
    out = []
    with open(path, "rb") as fh:
        for line in fh:
            raw = line.rstrip(b"\n").split(b"\t")
            vals = []
            for f in raw:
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
            blob = "\x1f".join(vals).encode()
            out.append(hashlib.md5(blob).hexdigest())
    return out


for table, ncols in TABLES:
    print("=" * 72)
    print(table)
    print("=" * 72)
    dead = psql("SELECT n_dead_tup||'|'||n_live_tup FROM pg_stat_user_tables "
                "WHERE relname='%s'" % table).strip()
    print("  n_dead_tup|n_live_tup = %s" % dead)

    cols = "||E'\\x1f'||".join("COALESCE(quote_nullable(c%d),'<NULL>')" % i
                              for i in range(1, ncols + 1))
    by_ctid = psql("SELECT md5(%s) FROM harv.%s ORDER BY ctid" % (cols, table)).split()
    unsorted = psql("SELECT md5(%s) FROM harv.%s" % (cols, table)).split()
    want = payload_digests(BASE + "/workbook-payloads/" + table + ".payload.tsv", ncols)

    print("  payload rows=%d  ctid-ordered rows=%d  unsorted rows=%d"
          % (len(want), len(by_ctid), len(unsorted)))
    print("  payload order == ctid order : %s" % (want == by_ctid))
    print("  payload order == unsorted   : %s" % (want == unsorted))
    if want != by_ctid:
        for i in range(min(len(want), len(by_ctid))):
            if want[i] != by_ctid[i]:
                print("  first ctid divergence at row %d" % (i + 1))
                break
    if unsorted != by_ctid:
        for i in range(min(len(unsorted), len(by_ctid))):
            if unsorted[i] != by_ctid[i]:
                print("  first unsorted-vs-ctid divergence at row %d" % (i + 1))
                break
    print()
