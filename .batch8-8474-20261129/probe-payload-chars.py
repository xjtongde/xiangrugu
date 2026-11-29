#!/usr/bin/env python3
"""Read-only probe of the batch-8 payload TSVs: escape inventory + field counts.

PATH DISCIPLINE: every path derives from the single pair (VAR, BATCH) below.
Used to design the symmetric escape decoder for the four-value isolated test.
"""
import json
import pathlib

BATCH = "batch8-8474"
VAR = pathlib.Path("/data/var/b-batch")     # container view of the host var dir
DIR = VAR / BATCH

SEQS = ("\\\\", "\\t", "\\n", "\\r")
contract = json.loads((DIR / "contract-eight-tables.json").read_text())["tables"]
total = 0
tot_esc = dict.fromkeys(SEQS, 0)
for t, e in contract.items():
    text = (DIR / ("%s.payload.tsv" % t)).read_bytes().decode("utf-8")
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    widths = sorted({len(ln.split("\t")) for ln in lines})
    c = {s: text.count(s) for s in SEQS}
    for k, v in c.items():
        tot_esc[k] += v
    total += len(lines)
    print("%-32s rows=%5d expect=%5d cols=%3d fieldcounts=%s escapes=%s"
          % (t, len(lines), e["expected_rows"], len(e["columns"]), widths, c))
print("total_rows=%d" % total)
print("escape_totals=%s" % tot_esc)
for t in contract:
    text = (DIR / ("%s.payload.tsv" % t)).read_text()
    for ln in text.split("\n"):
        if any(s in ln for s in ("\\t", "\\n", "\\r")):
            print("SAMPLE %-30s %r" % (t, ln[:160]))
            break