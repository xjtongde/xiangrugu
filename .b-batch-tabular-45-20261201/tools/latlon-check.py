r"""Are the latitude and longitude columns swapped relative to their headers?

That matters more than the numeric-format question, because a swapped coordinate pair is a
data error rather than a formatting loss. Two independent tests:

1. Range plausibility - China spans roughly 18-54 N and 73-135 E, so a column of values in
   one range is that coordinate regardless of what its header says.
2. Agreement with the header's own magnitude ordering over all rows, reported as the
   fraction of values that fall inside each plausible range.

Neither test relies on the header text being correct; both compare the values against
geography.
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

for col1 in (57, 58):
    idx0 = col1 - 1
    vals = [sh.cell_value(r, idx0) for r in range(1, sh.nrows)
            if sh.cell_type(r, idx0) == xlrd.XL_CELL_NUMBER
            and isinstance(sh.cell_value(r, idx0), float)]
    n = len(vals)
    in_lat = sum(1 for v in vals if 18 <= v <= 54)
    in_lon = sum(1 for v in vals if 73 <= v <= 135)
    print("col1=%d header=%r" % (col1, sh.cell_value(0, idx0)))
    print("   n=%d  min=%.4f max=%.4f" % (n, min(vals), max(vals)))
    print("   in 18..54 (China latitude)  : %d / %d = %.1f%%"
          % (in_lat, n, 100.0 * in_lat / n))
    print("   in 73..135 (China longitude): %d / %d = %.1f%%"
          % (in_lon, n, 100.0 * in_lon / n))
    print("   => behaves as %s by range"
          % ("LATITUDE" if in_lat > in_lon else "LONGITUDE"))
    print()

print("cross-check against another known-good column in the same sheet, if present:")
for c in range(sh.ncols):
    hv = str(sh.cell_value(0, c)).lower()
    if "lat" in hv or "long" in hv:
        print("   col1=%d header=%r" % (c + 1, sh.cell_value(0, c)))
