r"""Reload the two tables whose N fields were being stored as NULL, and prove the fix.

The comparison is cell-level, not aggregate. A table-wide md5 would show "changed" and
stop there; a per-column null count would accept a value that became the empty string
instead of the letter N, which is a different corruption with the same shape. So before
and after are captured as a position-keyed map of every field, and the diff is expected
to consist of exactly the N positions and nothing else.

The expected set is derived from the payload itself - every field whose raw bytes are
exactly "N" - rather than from a remembered total, so the assertion is that the loader
did what the payload says, not that a number I wrote down is reproducible.
"""
import json
import subprocess

CONTAINER = "xrg-iso-tab45-pg"
BASE = "/opt/mydocker/xiangrugu/data/var/b-batch/tabular-45-20261201/work/out"
BS = chr(92)

TABLES = [
    ("chinaw_master_beta_xls_u5f_1f56_f9b85183", 159, 2403),
    ("thdl_admareas_rev022401_xls_u5f_022a_b8028baf", 21, 165),
]


def psql(sql, stdin=None):
    return subprocess.run(
        ["docker", "exec", "-i", CONTAINER, "psql", "-U", "postgres", "-d", "xiangrugu",
         "-v", "ON_ERROR_STOP=1", "-At", "-F", "|"],
        input=stdin if stdin is not None else sql.encode(),
        capture_output=True)


def dump_cells(table, ncols):
    """Every field as row:col:quote_nullable, so two runs can be diffed per cell."""
    parts = []
    for i in range(1, ncols + 1):
        parts.append("r||':%d:'||coalesce(quote_nullable(c%d),'<NULL>')" % (i, i))
    expr = " || '|' || ".join(parts)
    q = ("WITH n AS (SELECT row_number() OVER () r, * FROM harv.%s) "
         "SELECT %s FROM n ORDER BY r" % (table, expr))
    o = psql(q)
    if o.returncode != 0:
        raise RuntimeError(o.stderr.decode()[:300])
    out = {}
    for line in o.stdout.decode().strip().splitlines():
        for tok in line.split("|"):
            # keys are "<row>:<col>" - the same space payload_N_positions uses
            parts = tok.split(":", 2)
            if len(parts) == 3:
                out[parts[0] + ":" + parts[1]] = parts[2]
    return out


def stats(table, ncols):
    nulls = " + ".join("count(*) FILTER (WHERE c%d IS NULL)" % i for i in range(1, ncols + 1))
    empties = " + ".join("count(*) FILTER (WHERE c%d = '')" % i for i in range(1, ncols + 1))
    nval = " + ".join("count(*) FILTER (WHERE c%d = 'N')" % i for i in range(1, ncols + 1))
    q = ("SELECT (SELECT count(*) FROM harv.{t})::text, ({n})::text, ({e})::text, ({v})::text "
         "FROM harv.{t} LIMIT 1").format(t=table, n=nulls, e=empties, v=nval)
    o = psql(q)
    f = o.stdout.decode().strip().split("|")
    return {"rows": int(f[0]), "nulls": int(f[1]), "empties": int(f[2]), "N": int(f[3])}


def payload_N_positions(path, ncols, nrows):
    """Positions (row, col) whose payload field is exactly the letter N."""
    pos = set()
    with open(path, "rb") as fh:
        for r, line in enumerate(fh, 1):
            fields = line.rstrip(b"\n").split(b"\t")
            for c, f in enumerate(fields, 1):
                if f == b"N":
                    pos.add("%d:%d" % (r, c))
    return pos


report = {}
for table, ncols, nrows in TABLES:
    path = BASE + "/workbook-payloads/" + table + ".payload.tsv"
    print("=" * 74)
    print(table)
    print("=" * 74)

    before_stats = stats(table, ncols)
    before = dump_cells(table, ncols)
    print("  before: rows=%d nulls=%d empties=%d N-values=%d cells=%d"
          % (before_stats["rows"], before_stats["nulls"], before_stats["empties"],
             before_stats["N"], len(before)))

    expect_N = payload_N_positions(path, ncols, nrows)
    print("  payload fields equal to bare N: %d" % len(expect_N))

    psql("TRUNCATE harv.%s" % table)
    cp = ("\\copy harv.%s FROM stdin WITH (FORMAT text, DELIMITER E'\\t', NULL '\\N')\n"
          % table)
    r = psql(None, stdin=cp.encode() + open(path, "rb").read())
    err = r.stderr.decode().strip()
    print("  reload rc=%d %s" % (r.returncode, ("stderr=" + err[:150]) if err else "stderr empty"))

    after_stats = stats(table, ncols)
    after = dump_cells(table, ncols)
    print("  after : rows=%d nulls=%d empties=%d N-values=%d cells=%d"
          % (after_stats["rows"], after_stats["nulls"], after_stats["empties"],
             after_stats["N"], len(after)))

    changed = {k for k in before if k in after and before[k] != after[k]}
    added = set(after) - set(before)
    removed = set(before) - set(after)
    print("  cells changed: %d   added: %d   removed: %d"
          % (len(changed), len(added), len(removed)))

    # (5) cell-level assertion: every expected N was NULL before and 'N' after
    wrong_before = [p for p in expect_N if before.get(p) != "<NULL>"]
    wrong_after = [p for p in expect_N if after.get(p) != "'N'"]
    print("  expected-N positions whose BEFORE value was not NULL : %d" % len(wrong_before))
    print("  expected-N positions whose AFTER  value is not 'N'  : %d %s"
          % (len(wrong_after), wrong_after[:5]))

    # no other cell may have moved
    extra = changed - expect_N
    print("  changed cells outside the N set                    : %d %s"
          % (len(extra), sorted(extra)[:5]))

    # the specific failure mode the lead called out: N became '' instead of 'N'
    became_empty = [p for p in expect_N if after.get(p) == "''"]
    print("  N positions that became empty string (must be 0)   : %d" % len(became_empty))

    ok = (not wrong_before and not wrong_after and not extra and not became_empty
          and not added and not removed
          and after_stats["rows"] == before_stats["rows"]
          and after_stats["empties"] == before_stats["empties"])
    print("  VERDICT: %s" % ("PASS" if ok else "FAIL"))
    print()
    report[table] = {"ok": ok, "before": before_stats, "after": after_stats,
                     "expect_N": len(expect_N), "changed": len(changed),
                     "extra": len(extra), "became_empty": len(became_empty)}

json.dump(report, open(BASE + "/reinstall2-result.json", "w"), ensure_ascii=False, indent=1)
allok = all(v["ok"] for v in report.values())
print("ALL TABLES PASS" if allok else "FAILURES PRESENT")
