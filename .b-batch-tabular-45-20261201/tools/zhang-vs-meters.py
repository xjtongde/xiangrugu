r"""Why do the metres columns fail the round trip while the zhang columns do not?

The two are stored side by side for the same physical quantity, so if rounding were the
only factor both would fail at similar rates. A clean split between them means something
structural: either the zhang columns hold integers (which render exactly through
str(int(v))) or they are mostly empty, and the metres columns hold the repeating decimals.

Counting numeric cells per column, and how many of those are integral, separates those
explanations. It also checks the ratio between paired columns, which confirms which one is
zhang and which is metres: metres = zhang * 3.2 if zhang is the larger unit value.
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

PAIRS = [
    (130, 131, "wall height"),
    (132, 133, "base thickness"),
    (134, 135, "top thickness"),
    (150, 151, "depth of moat"),
    (152, 153, "width of moat"),
]

print("column stats: numeric cells / integral / non-integral / roundtrip failures")
print()
def stats(c):
    num = integ = nonint = fail = 0
    for r in range(1, sh.nrows):
        if sh.cell_type(r, c - 1) != xlrd.XL_CELL_NUMBER:
            continue
        v = sh.cell_value(r, c - 1)
        if not isinstance(v, float):
            continue
        num += 1
        if v.is_integer():
            integ += 1
            if float(str(int(v))) != v:
                fail += 1
        else:
            nonint += 1
            if float("%.15g" % v) != v:
                fail += 1
    return num, integ, nonint, fail

for zh, me, label in PAIRS:
    a = stats(zh)
    b = stats(me)
    print("  %-16s zhang c%-4d num=%-5d integral=%-5d nonint=%-5d rt_fail=%d"
          % (label, zh, a[0], a[1], a[2], a[3]))
    print("  %-16s meter c%-4d num=%-5d integral=%-5d nonint=%-5d rt_fail=%d"
          % ("", me, b[0], b[1], b[2], b[3]))
    print()

print("c58 and c126 detail (are these numeric at all, and what kind):")
for c in (58, 126):
    num = integ = nonint = fail = 0
    samples = []
    for r in range(1, sh.nrows):
        if sh.cell_type(r, c - 1) != xlrd.XL_CELL_NUMBER:
            continue
        v = sh.cell_value(r, c - 1)
        if not isinstance(v, float):
            continue
        num += 1
        if v.is_integer():
            integ += 1
            if float(str(int(v))) != v:
                fail += 1
                if len(samples) < 5:
                    samples.append((r + 1, v, str(int(v)), "INT_FAIL"))
        else:
            nonint += 1
            if float("%.15g" % v) != v:
                fail += 1
                if len(samples) < 5:
                    samples.append((r + 1, v, "%.15g" % v, "NONINT_FAIL"))
    print("  c%-4d numeric=%-5d integral=%-5d nonint=%-5d rt_fail=%-4d  samples=%s"
          % (c, num, integ, nonint, fail, samples))

print()
print("What cell TYPE does c58 hold for the cells that failed?")
for r in range(1, sh.nrows):
    if sh.cell_type(r, 57) == xlrd.XL_CELL_NUMBER:
        v = sh.cell_value(r, 57)
        if isinstance(v, float):
            txt = str(int(v)) if v.is_integer() else "%.15g" % v
            if float(txt) != v:
                print("   row %d  type=NUMBER  raw=%r  text=%r" % (r + 1, v, txt))
                # what is in the neighbouring hanzi column on the same row
                print("      c57(lat)=%r  c59(late qing province hanzi)=%r"
                      % (sh.cell_value(r, 56), sh.cell_value(r, 58)))
