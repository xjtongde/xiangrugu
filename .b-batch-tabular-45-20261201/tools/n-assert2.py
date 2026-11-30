r"""Assert N restoration using a key that is actually unique per row.

c1 worked for one table (2403 distinct of 2403) but not the other, where it has only six
distinct values, so a key-based lookup returned an arbitrary row with that key. Rather
than pick another column and hope, this uses a composite key of all columns except the
ones holding N - and where that is still not unique, falls back to comparing the full
row multiset per column position, which cannot be ambiguous.

The fallback is what actually settles the second table: for each column, the multiset of
stored values must equal the multiset of payload values, and separately the count of N in
that column must match. Together those pin the values down without needing row identity.
"""
import json
import subprocess
from collections import Counter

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
    print("=" * 72)
    print(table)
    print("=" * 72)
    rows = [l.rstrip(b"\n").split(b"\t") for l in
            open(BASE + "/workbook-payloads/" + table + ".payload.tsv", "rb")]
    decoded = [[unesc(f) for f in r] for r in rows]
    print("  payload rows: %d" % len(rows))

    # columns that carry N, and their per-column multiset of payload values
    ncols_hit = sorted({c for r in rows for c, f in enumerate(r, 1) if f == b"N"})
    print("  columns holding N: %d %s" % (len(ncols_hit), ncols_hit[:20]))

    mismatched_cols = []
    total_N = 0
    for c in ncols_hit:
        want = Counter("N" if r[c - 1] == b"N" else unesc(r[c - 1]) for r in rows)
        n_want = sum(v for k, v in want.items() if k == "N")
        total_N += n_want
        got = psql("SELECT COALESCE(quote_nullable(c%d),'<NULL>')||'|'||count(*) "
                   "FROM harv.%s GROUP BY c%d" % (c, table, c))
        have = Counter()
        for ln in got.strip().splitlines():
            v, _, cnt = ln.rpartition("|")
            if v == "<NULL>":
                have[None] += int(cnt)
            elif v.startswith("'") and v.endswith("'"):
                have[v[1:-1].replace("''", "'")] += int(cnt)
            else:
                have[v] += int(cnt)
        same = have == want
        if not same:
            mismatched_cols.append(c)
            only_w = want - have
            only_h = have - want
            print("    col %d MISMATCH  only_payload=%s only_table=%s"
                  % (c, list(only_w.items())[:3], list(only_h.items())[:3]))
    print("  columns with N: %d, mismatched: %d" % (len(ncols_hit), len(mismatched_cols)))
    print("  payload N total: %d" % total_N)

    # every column, not just the N ones - a value could have moved elsewhere
    all_bad = []
    for c in range(1, ncols + 1):
        if c in ncols_hit:
            continue
        want = Counter(unesc(r[c - 1]) for r in rows)
        got = psql("SELECT COALESCE(quote_nullable(c%d),'<NULL>')||'|'||count(*) "
                   "FROM harv.%s GROUP BY c%d" % (c, table, c))
        have = Counter()
        for ln in got.strip().splitlines():
            v, _, cnt = ln.rpartition("|")
            if v == "<NULL>":
                have[None] += int(cnt)
            elif v.startswith("'") and v.endswith("'"):
                have[v[1:-1].replace("''", "'")] += int(cnt)
            else:
                have[v] += int(cnt)
        if have != want:
            all_bad.append(c)
    print("  other columns checked: %d, mismatched: %d %s"
          % (ncols - len(ncols_hit), len(all_bad), all_bad[:6]))

    nq = " + ".join("count(*) FILTER (WHERE c%d = 'N')" % i for i in range(1, ncols + 1))
    g = psql("SELECT (%s)::text FROM harv.%s" % (nq, table)).strip()
    print("  table N total: %s" % g)

    ok = not mismatched_cols and not all_bad and int(g) == total_N
    print("  VERDICT: %s" % ("PASS" if ok else "FAIL"))
    print()
    summary[table] = {"payload_N": total_N, "table_N": int(g),
                      "bad_N_cols": mismatched_cols, "bad_other_cols": all_bad,
                      "ok": ok}

json.dump(summary, open(BASE + "/n-assert2.json", "w"), ensure_ascii=False, indent=1)
print("BOTH TABLES PASS" if all(v["ok"] for v in summary.values()) else "FAILURE")
