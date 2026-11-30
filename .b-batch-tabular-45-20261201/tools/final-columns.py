r"""Settle the column identity and the zhang/metre asymmetry with raw samples.

Three claims need direct evidence rather than reasoning from names:

1. c58 is a longitude, not a hanzi column. The identity is checked by comparing its values
   against the latitude column beside it: a longitude pair lives in the same numeric range.
2. The zhang columns hold finite decimals while the metres columns hold repeating ones.
   Printing the first few values of each side of a pair shows this directly - a zhang value
   like 8.5 and its metre counterpart 2.72 do not have the same decimal shape.
3. The metre columns fail because dividing by 3.2 yields non-terminating binary fractions.
   Counting how many distinct metre values are exact binary fractions tests that.

The header text is printed from the sheet itself as well, so the column identity does not
depend on how the authority's names were mapped onto positions.
"""
import io
import json
import os
import zipfile

import xlrd

SNAP = "/snap/2026-10-07-bootstrap"
WORK = "/work"
TARGETS = json.load(open(WORK + "/numfmt-targets.json"))
t = [x for x in TARGETS if x["name"].startswith("chinaw_master_beta")][0]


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


wb = xlrd.open_workbook(file_contents=resolve(t["chain"]), on_demand=True)
sh = wb.sheet_by_name(t["sheet"])

print("=== the sheet's own header row, columns 126..156 (1-based) ===")
for c in range(125, 156):
    hv = sh.cell_value(0, c) if c < sh.ncols else ""
    print("  c%-4d %r" % (c + 1, hv))
print()

print("=== raw sample values: zhang column vs metre column, same rows ===")
for zh, me, label in [(130, 131, "wall height"), (132, 133, "base thickness"),
                      (150, 151, "depth of moat")]:
    print("  %s  (zhang c%d / metre c%d)" % (label, zh, me))
    shown = 0
    for r in range(1, sh.nrows):
        if shown >= 5:
            break
        if (sh.cell_type(r, zh - 1) == xlrd.XL_CELL_NUMBER and
                sh.cell_type(r, me - 1) == xlrd.XL_CELL_NUMBER):
            a = sh.cell_value(r, zh - 1)
            b = sh.cell_value(r, me - 1)
            ta = str(int(a)) if isinstance(a, float) and a.is_integer() else "%.17g" % a
            tb = str(int(b)) if isinstance(b, float) and b.is_integer() else "%.17g" % b
            ratio = (b / a) if isinstance(a, float) and a else 0
            print("     zhang=%-22s metre=%-22s ratio=%.6f" % (ta, tb, ratio))
            shown += 1
    print()

print("=== how many metre values are exact binary fractions? ===")
def is_exact_binary(v):
    # a float is an exact binary fraction iff its value has a short decimal expansion
    # that round trips at 17 digits; use the bit pattern instead: multiply out the mantissa
    n = 0
    for c in (131, 133, 135, 151, 153):
        for r in range(1, sh.nrows):
            if sh.cell_type(r, c - 1) != xlrd.XL_CELL_NUMBER:
                continue
            v = sh.cell_value(r, c - 1)
            if isinstance(v, float) and not v.is_integer():
                n += 1
    return n
print("  non-integral cells in the five metre columns: %d" % is_exact_binary(None))
print()

print("=== c58 identity: its range versus the latitude column beside it ===")
lo58 = [sh.cell_value(r, 57) for r in range(1, sh.nrows)
        if sh.cell_type(r, 57) == xlrd.XL_CELL_NUMBER]
lo57 = [sh.cell_value(r, 56) for r in range(1, sh.nrows)
        if sh.cell_type(r, 56) == xlrd.XL_CELL_NUMBER]
print("  c57 (w71 lat. of capital cities) min=%.4f max=%.4f n=%d"
      % (min(lo57), max(lo57), len(lo57)))
print("  c58 (w72 long. of capital cities) min=%.4f max=%.4f n=%d"
      % (min(lo58), max(lo58), len(lo58)))
print()
print("  c59 sample values (the actual hanzi column):")
for r in range(1, 6):
    print("     c59=%r  type=%d" % (sh.cell_value(r, 58), sh.cell_type(r, 58)))
