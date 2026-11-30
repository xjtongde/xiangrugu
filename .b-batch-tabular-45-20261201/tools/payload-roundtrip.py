r"""Check the payload file itself, not a re-render of the source.

The earlier scan re-rendered source cells and asked whether its own rendering round
tripped. That answers a hypothetical. What matters is the bytes on disk - those are what
COPY loads - so this reads the payload, unescapes each field the way COPY will, and
compares the parsed value against the source cell at the same position.

Rows are aligned by position rather than by content, because the payload is produced by a
straight scan of the sheet and a positional comparison is what proves nothing shifted.
Any width or row-count difference is reported before values are compared, so a structural
change cannot masquerade as a value difference.
"""
import io
import json
import os
import sys
import zipfile

import xlrd

SNAP = "/snap/2026-10-07-bootstrap"
WORK = "/work"
OUT = WORK + "/out"
TARGET = "chinaw_master_beta_xls_u5f_1f56_f9b85183"


def resolve(chain):
    segs = chain.split("!")
    blob = open(os.path.join(SNAP, segs[0]), "rb").read()
    target = "/".join(segs[1:])

    def fm(n, p):
        if p in n:
            return p
        ex = [x for x in n if x.endswith("/" + p) or x == p]
        if ex:
            return ex[0]
        ci = [x for x in n if x.lower() == p.lower()]
        if ci:
            return ci[0]
        c = [x for x in n if x.replace("\\", "/").lower().endswith("/" + p.lower())]
        return c[0] if c else None

    def find(z, p):
        h = fm(z.namelist(), p)
        if h is not None:
            return z.read(h)
        parts = p.split("/")
        for i in range(len(parts), 0, -1):
            pre = "/".join(parts[:i])
            h = fm(z.namelist(), pre)
            if h is None:
                continue
            d = z.read(h)
            rest = "/".join(parts[i:])
            try:
                inner = zipfile.ZipFile(io.BytesIO(d))
            except Exception:
                if rest:
                    continue
                return d
            return find(inner, rest) if rest else d
        raise KeyError(p)

    return find(zipfile.ZipFile(io.BytesIO(blob)), target)


def unescape(field):
    """Undo the COPY text escaping used when the payload was written."""
    out = []
    i = 0
    while i < len(field):
        ch = field[i]
        if ch == "\\" and i + 1 < len(field):
            nxt = field[i + 1]
            if nxt == "\\":
                out.append("\\")
                i += 2
                continue
            if nxt == "t":
                out.append("\t")
                i += 2
                continue
            if nxt == "n":
                out.append("\n")
                i += 2
                continue
            if nxt == "r":
                out.append("\r")
                i += 2
                continue
        out.append(ch)
        i += 1
    return "".join(out)


targets = json.load(open(WORK + "/numfmt-targets.json"))
t = [x for x in targets if x["name"] == TARGET][0]

wb = xlrd.open_workbook(file_contents=resolve(t["chain"]), on_demand=True)
sh = wb.sheet_by_name(t["sheet"])
ncols = min(sh.ncols, t["ncols"])

payload_path = os.path.join(OUT, "workbook-payloads", TARGET + ".payload.tsv")
raw = open(payload_path, "rb").read().decode("utf-8")
lines = raw.split("\n")
if lines and lines[-1] == "":
    lines.pop()

print("payload rows : %d   (source data rows %d)" % (len(lines), sh.nrows - 1))
if len(lines) != sh.nrows - 1:
    print("STRUCTURAL MISMATCH: row count differs, aborting value comparison")
    sys.exit(1)

widths = set(l.count("\t") + 1 for l in lines)
print("payload widths: %s   (expected %d)" % (sorted(widths), ncols))
if len(widths) != 1 or ncols not in widths:
    print("STRUCTURAL MISMATCH: column widths")
    sys.exit(1)

num_cells = 0
int_cells = 0
nonint_cells = 0
rt_fail_old = 0
rt_fail_new = 0
mismatch = []
dot0 = 0

for r, line in enumerate(lines):
    fields = line.split("\t")
    for c in range(ncols):
        typ = sh.cell_type(r + 1, c)
        if typ != xlrd.XL_CELL_NUMBER:
            continue
        v = sh.cell_value(r + 1, c)
        if not isinstance(v, float):
            continue
        num_cells += 1
        text = unescape(fields[c])
        if v.is_integer():
            int_cells += 1
            if text.endswith(".0"):
                dot0 += 1
        else:
            nonint_cells += 1
        try:
            back = float(text)
        except Exception:
            mismatch.append((r + 1, c + 1, text, v, "unparseable"))
            continue
        if back != v:
            rt_fail_new += 1
            if len(mismatch) < 10:
                mismatch.append((r + 1, c + 1, text, v, "%.3e" % abs(back - v)))

print()
print("numeric cells in payload paths : %d" % num_cells)
print("  integer cells                : %d   rendered with .0: %d" % (int_cells, dot0))
print("  non-integer cells            : %d" % nonint_cells)
print()
print("PAYLOAD TEXT -> SOURCE FLOAT mismatches : %d" % rt_fail_new)
if mismatch:
    print("first mismatches:")
    for m in mismatch[:10]:
        print("   ", m)
print()
print("VERDICT:", "PASS - every numeric cell round trips to its source float"
      if rt_fail_new == 0 and dot0 == 0 else "FAIL")

json.dump({"table": TARGET, "rows": len(lines), "cols": ncols,
           "numeric_cells": num_cells, "integer_cells": int_cells,
           "non_integer_cells": nonint_cells,
           "dot0_violations": dot0,
           "roundtrip_failures": rt_fail_new,
           "verdict": "PASS" if rt_fail_new == 0 and dot0 == 0 else "FAIL"},
          open(os.path.join(OUT, "payload-roundtrip.json"), "w"),
          ensure_ascii=False, indent=1)
