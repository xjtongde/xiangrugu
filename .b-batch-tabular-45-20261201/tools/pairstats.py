r"""Non-integral counts for the remaining paired columns, read from the sheet header row.

The paired table needs the same two numbers (failures, non-integral cells) for every
column of every pair. The earlier run covered five of seven pairs, so the last two were
left blank; this fills them in from the source rather than by extrapolation.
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

print("col1  header                                            nonint  fail")
print("-" * 82)
for col1 in (130, 131, 132, 133, 134, 135, 136, 137, 138, 139, 150, 151, 152, 153):
    idx0 = col1 - 1
    nonint = fail = 0
    for r in range(1, sh.nrows):
        if sh.cell_type(r, idx0) != xlrd.XL_CELL_NUMBER:
            continue
        v = sh.cell_value(r, idx0)
        if not isinstance(v, float) or v.is_integer():
            continue
        nonint += 1
        if float("%.15g" % v) != v:
            fail += 1
    print("%-5d %-50s %-7d %d"
          % (col1, str(sh.cell_value(0, idx0)).strip()[:50], nonint, fail))
