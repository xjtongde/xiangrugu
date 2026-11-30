r"""Assert the N restoration by row identity rather than by row position.

The previous assertion compared payload row number to physical row number, which only
works if the load preserved order. It did not for one of the two tables, so the check
failed for a reason that has nothing to do with the values.

Identity-based comparison avoids the issue: each payload row carries a key (c1) that is
unique in both tables (2403 distinct of 2403), so the payload's N positions can be
translated into "in the row whose c1 is GD007, column 86 must be the letter N". If that
holds for all 2,709 positions, the load is correct regardless of write order.
"""
import json
import subprocess

CONTAINER = "xrg-iso-tab45-pg"
BASE = "/opt/mydocker/xiangrugu/data/var/b-batch/tabular-45-20261201/work/out"
BS = chr(92)


def psql(sql):
    o = subprocess.run(["docker", "exec", "-i", CONTAINER, "psql", "-U", "postgres",
                        "-d", "xiangrugu", "-At", "-F", "|", "-c", sql],
                       capture_output=True, text=True)
    if o.returncode != 0:
        raise RuntimeError(o.stderr.strip()[:300])
    return o.stdout


def unesc(f):
    if f == (BS + "N").encode():
        return None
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
    return "".join(buf)


TABLES = [("chinaw_master_beta_xls_u5f_1f56_f9b85183", 159),
          ("thdl_admareas_rev022401_xls_u5f_022a_b8028baf", 21)]

summary = {}
for table, ncols in TABLES:
    print("=" * 70)
    print(table)
    print("=" * 70)
    path = BASE + "/workbook-payloads/" + table + ".payload.tsv"
    rows = [l.rstrip(b"\n").split(b"\t") for l in open(path, "rb")]

    # key = c1; confirm uniqueness so identity comparison is well defined
    keys = [unesc(r[0]) for r in rows]
    print("  payload rows=%d  distinct c1=%d" % (len(rows), len(set(keys))))

    cases = []
    for row, key in zip(rows, keys):
        for c, f in enumerate(row, 1):
            if f == b"N":
                cases.append((key, c))
    print("  N positions total: %d" % len(cases))

    # one query per distinct column that holds N, keyed by c1
    by_col = {}
    for key, c in cases:
        by_col.setdefault(c, []).append(key)

    wrong = []
    for c, ks in sorted(by_col.items()):
        inlist = ",".join("'" + k.replace("'", "''") + "'" for k in ks)
        got = psql("SELECT c1||'|'||COALESCE(quote_nullable(c%d),'<NULL>') FROM harv.%s "
                   "WHERE c1 IN (%s)" % (c, table, inlist))
        m = {}
        for ln in got.strip().splitlines():
            k, _, v = ln.partition("|")
            m[k] = v
        for k in ks:
            if m.get(k) != "'N'":
                wrong.append((k, c, m.get(k)))
    print("  N positions checked by c1 identity: %d" % len(cases))
    print("  wrong: %d %s" % (len(wrong), wrong[:5]))

    nq = " + ".join("count(*) FILTER (WHERE c%d = 'N')" % i for i in range(1, ncols + 1))
    eqt = " + ".join("count(*) FILTER (WHERE c%d = '')" % i for i in range(1, ncols + 1))
    nlq = " + ".join("count(*) FILTER (WHERE c%d IS NULL)" % i for i in range(1, ncols + 1))
    g = psql("SELECT (%s)||'|'||(%s)||'|'||(%s) FROM harv.%s"
             % (nq, eqt, nlq, table)).strip().split("|")
    print("  table totals: N=%s empty=%s NULL=%s" % (g[0], g[1], g[2]))

    ok = len(wrong) == 0 and int(g[0]) == len(cases) and g[2] == "0"
    print("  VERDICT: %s" % ("PASS" if ok else "FAIL"))
    print()
    summary[table] = {"N_positions": len(cases), "wrong": len(wrong),
                      "N_in_table": int(g[0]), "empty": int(g[1]),
                      "null": int(g[2]), "ok": ok}

json.dump(summary, open(BASE + "/n-assert.json", "w"), ensure_ascii=False, indent=1)
print("BOTH TABLES PASS" if all(v["ok"] for v in summary.values()) else "FAILURE")
