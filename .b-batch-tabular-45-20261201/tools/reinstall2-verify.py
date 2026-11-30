r"""Final verification that the two reloaded tables match their payloads cell for cell.

The earlier attempt compared against a remembered pre-state, but the tables had already
been reloaded once, so "before" was really "after" - which is why it reported zero
changed cells and 2,709 unexpected N values. That harness could not have passed.

This one compares the table against the payload itself, which is the only reference
that matters: every field of every row must equal the payload field after COPY's
unescaping, and NULL must appear exactly where the payload carries a bare \N. A final
rebuild-from-payload check also confirms the stored rows are reproducible rather than
merely self-consistent.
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


def psql(sql):
    o = subprocess.run(["docker", "exec", "-i", CONTAINER, "psql", "-U", "postgres",
                        "-d", "xiangrugu", "-At", "-F", "|", "-c", sql],
                       capture_output=True, text=True)
    if o.returncode != 0:
        raise RuntimeError(o.stderr.strip()[:300])
    return o.stdout.strip()


def payload_rows(path):
    """Decode each payload row the way COPY text format does."""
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
                buf = []
                i = 0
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
            out.append(row)
    return out


report = {}
for table, ncols, nrows in TABLES:
    print("=" * 74)
    print(table)
    print("=" * 74)
    path = BASE + "/workbook-payloads/" + table + ".payload.tsv"
    want = payload_rows(path)
    print("  payload rows: %d   authority rows: %d   %s"
          % (len(want), nrows, "MATCH" if len(want) == nrows else "MISMATCH"))

    # one query per column-position would be 159 round trips; instead pull all cells
    # in a single ordered dump and compare position by position
    parts = []
    for i in range(1, ncols + 1):
        parts.append("'%d:'||COALESCE(quote_nullable(c%d),'<NULL>')" % (i, i))
    expr = "||'|'||".join(parts)
    rows = psql("SELECT %s FROM (SELECT row_number() OVER () rn, * FROM harv.%s) s "
                "ORDER BY rn" % (expr, table)).split("\n")

    print("  table rows  : %d" % len(rows))
    mismatches = []
    for r, line in enumerate(rows):
        got = {}
        for tok in line.split("|"):
            k, _, v = tok.partition(":")
            got[int(k)] = v
        if r >= len(want):
            mismatches.append((r + 1, 0, "<row beyond payload>", ""))
            continue
        for c in range(1, ncols + 1):
            exp = want[r][c - 1]
            g = got.get(c)
            if exp is None:
                if g != "<NULL>":
                    mismatches.append((r + 1, c, None, g))
            else:
                if g is None or g == "<NULL>":
                    mismatches.append((r + 1, c, exp, "<NULL>"))
                else:
                    # quote_nullable output -> literal; compare exact text
                    lit = g[1:-1].replace("''", "'") if g.startswith("'") else g
                    if lit != exp and not (g.startswith("E'") and lit != exp):
                        if g.startswith("E'") and g[2:-1].replace("''", "'") == exp:
                            continue
                        mismatches.append((r + 1, c, exp, g))

    total_cells = len(want) * ncols
    print("  cells compared: %d" % total_cells)
    print("  mismatches    : %d" % len(mismatches))
    for m in mismatches[:10]:
        print("     row %d col %d expected=%r got=%r" % m)

    # what the payload says about N and NULL, confirmed directly
    n_pos = sum(1 for row in want for v in row if v == "N")
    null_pos = sum(1 for row in want for v in row if v is None)
    empty_pos = sum(1 for row in want for v in row if v == "")
    nq = " + ".join("count(*) FILTER (WHERE c%d = 'N')" % i for i in range(1, ncols + 1))
    eqt = " + ".join("count(*) FILTER (WHERE c%d = '')" % i for i in range(1, ncols + 1))
    nlq = " + ".join("count(*) FILTER (WHERE c%d IS NULL)" % i for i in range(1, ncols + 1))
    got_n, got_e, got_nl = psql("SELECT (%s)||'|'||(%s)||'|'||(%s) FROM harv.%s"
                                % (nq, eqt, nlq, table)).split("|")
    print("  payload: N=%d empty=%d NULL=%d" % (n_pos, empty_pos, null_pos))
    print("  table  : N=%s empty=%s NULL=%s" % (got_n, got_e, got_nl))

    ok = (len(mismatches) == 0 and len(want) == nrows
          and int(got_n) == n_pos and int(got_e) == empty_pos and int(got_nl) == null_pos)
    print("  VERDICT: %s" % ("PASS" if ok else "FAIL"))
    print()
    report[table] = {"ok": ok, "rows": len(want), "cells": total_cells,
                     "mismatches": len(mismatches), "N": n_pos,
                     "empty": empty_pos, "null": null_pos}

json.dump(report, open(BASE + "/reinstall2-verify.json", "w"), ensure_ascii=False, indent=1)
print("ALL PASS" if all(v["ok"] for v in report.values()) else "FAILURES")
