r"""Rebuild one payload with an exact float rendering, changing nothing else.

The original rendered non-integer floats with "%.15g", which for values produced by
multiplying a zhang measurement by 10/3 lands on a repeating decimal and truncates: the
text then parses back to a different float than the source cell held. repr gives the
shortest text that parses back to the identical float, so the payload carries the source
value exactly.

The risk in a rebuild is that it quietly changes something else - row order, escaping,
empty-string handling, the treatment of integers. So this reproduces the surrounding
behaviour byte for byte and then proves it: the only expected difference is in cells whose
original text did not round trip, and every other byte must be identical. That comparison
is done by resolving the original payload against the new one cell by cell, not by
trusting that the code is the same.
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


def esc(s):
    return (s.replace("\\", "\\\\").replace("\t", "\\t")
             .replace("\n", "\\n").replace("\r", "\\r"))


def cell_text_old(sh, r, c, datemode):
    """The rendering used for the payload being replaced."""
    t = sh.cell_type(r, c)
    if t in (xlrd.XL_CELL_EMPTY, xlrd.XL_CELL_BLANK):
        return ""
    v = sh.cell_value(r, c)
    if t == xlrd.XL_CELL_TEXT:
        return v if isinstance(v, str) else str(v)
    if t == xlrd.XL_CELL_NUMBER:
        if isinstance(v, float) and v.is_integer():
            return str(int(v))
        return repr(v) if not isinstance(v, float) else ("%.15g" % v)
    if t == xlrd.XL_CELL_DATE:
        try:
            y, m, d, hh, mm, ss = xlrd.xldate_as_tuple(v, datemode)
        except Exception:
            return repr(v)
        if (hh, mm, ss) == (0, 0, 0):
            return "%04d-%02d-%02d" % (y, m, d)
        return "%04d-%02d-%02dT%02d:%02d:%02d" % (y, m, d, hh, mm, ss)
    if t == xlrd.XL_CELL_BOOLEAN:
        return "TRUE" if v else "FALSE"
    if t == xlrd.XL_CELL_ERROR:
        return "#ERROR"
    return "" if v is None else str(v)


def cell_text_new(sh, r, c, datemode):
    """Only the non-integer float branch differs; everything else is identical."""
    t = sh.cell_type(r, c)
    if t in (xlrd.XL_CELL_EMPTY, xlrd.XL_CELL_BLANK):
        return ""
    v = sh.cell_value(r, c)
    if t == xlrd.XL_CELL_TEXT:
        return v if isinstance(v, str) else str(v)
    if t == xlrd.XL_CELL_NUMBER:
        if isinstance(v, float) and v.is_integer():
            return str(int(v))
        # repr is the shortest text that parses back to this exact float
        return repr(v)
    if t == xlrd.XL_CELL_DATE:
        try:
            y, m, d, hh, mm, ss = xlrd.xldate_as_tuple(v, datemode)
        except Exception:
            return repr(v)
        if (hh, mm, ss) == (0, 0, 0):
            return "%04d-%02d-%02d" % (y, m, d)
        return "%04d-%02d-%02dT%02d:%02d:%02d" % (y, m, d, hh, mm, ss)
    if t == xlrd.XL_CELL_BOOLEAN:
        return "TRUE" if v else "FALSE"
    if t == xlrd.XL_CELL_ERROR:
        return "#ERROR"
    return "" if v is None else str(v)


TARGET = "chinaw_master_beta_xls_u5f_1f56_f9b85183"
targets = json.load(open(WORK + "/numfmt-targets.json"))
t = [x for x in targets if x["name"] == TARGET][0]

blob = resolve(t["chain"])
wb = xlrd.open_workbook(file_contents=blob, on_demand=True)
sh = wb.sheet_by_name(t["sheet"])
ncols = min(sh.ncols, t["ncols"])

old_lines, new_lines = [], []
changed_cells = []
for r in range(1, sh.nrows):
    o = [esc(cell_text_old(sh, r, c, wb.datemode)) for c in range(ncols)]
    n = [esc(cell_text_new(sh, r, c, wb.datemode)) for c in range(ncols)]
    for c in range(ncols):
        if o[c] != n[c]:
            changed_cells.append((r + 1, c + 1, o[c], n[c],
                                  sh.cell_value(r, c)))
    old_lines.append("\t".join(o) + "\n")
    new_lines.append("\t".join(n) + "\n")

old_blob = "".join(old_lines).encode("utf-8")
new_blob = "".join(new_lines).encode("utf-8")

existing = open(os.path.join(OUT, "workbook-payloads",
                             TARGET + ".payload.tsv"), "rb").read()

print("rows=%d cols=%d" % (sh.nrows - 1, ncols))
print("rendered old equals file on disk : %s" % (old_blob == existing))
print("changed cells                    : %d" % len(changed_cells))
print("old bytes                        : %d" % len(existing))
print("new bytes                        : %d" % len(new_blob))
print()
print("first 6 changed cells (row, col, old text, new text, source float):")
for row, col, o, n, v in changed_cells[:6]:
    print("  r%-5d c%-4d %-22r -> %-24r  src=%r" % (row, col, o, n, v))

# every change must be a non-integer float whose old text did not round trip
bad = []
for row, col, o, n, v in changed_cells:
    if not isinstance(v, float):
        bad.append((row, col, "not a float"))
        continue
    if v.is_integer():
        bad.append((row, col, "integer changed"))
        continue
    if float(o) == v:
        bad.append((row, col, "old text already exact"))
        continue
    if float(n) != v:
        bad.append((row, col, "new text not exact"))
print()
print("changes that are NOT justified round-trip repairs: %d" % len(bad))
for b in bad[:10]:
    print("   ", b)

if old_blob != existing:
    print("\nREFUSING: reconstructed old payload differs from the file on disk")
    sys.exit(1)

open(os.path.join(OUT, "workbook-payloads", TARGET + ".payload.tsv"), "wb").write(new_blob)
json.dump({"table": TARGET, "rows": sh.nrows - 1, "cols": ncols,
           "changed_cells": len(changed_cells),
           "unjustified_changes": len(bad),
           "old_sha256": __import__("hashlib").sha256(existing).hexdigest(),
           "new_sha256": __import__("hashlib").sha256(new_blob).hexdigest()},
          open(os.path.join(OUT, "rebuild-chinaw.json"), "w"),
          ensure_ascii=False, indent=1)
print("\nWROTE new payload")
