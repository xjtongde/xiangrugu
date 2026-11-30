r"""Measure every round-trip failure, not just the first 500 the scan kept.

The scan truncated its offender list, so the distribution above describes a sample. What
the adjudication needs is the worst case across all 4256 cells: the maximum relative error
and the maximum absolute error decide whether %%.15g rounding stays within the noise the
source float already carries.

repr is measured at the same time as a comparison. If repr round-trips every one of these
values exactly, then the precision loss is a property of the chosen format rather than of
the data, and switching formats would recover it with no other change.
"""
import json
import os
import subprocess
import sys
import io
import zipfile

import xlrd

SNAP = "/snap/2026-10-07-bootstrap"
WORK = "/work"
TARGETS = json.load(open(WORK + "/numfmt-targets.json"))


def resolve(chain):
    segs = chain.split("!")
    blob = open(os.path.join(SNAP, segs[0]), "rb").read()
    if len(segs) == 1:
        return blob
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


n_rt_fail = 0
n_rt_exact = 0
n_repr_fail = 0
worst_rel = (0.0, None)
worst_abs = (0.0, None)
per_table = {}

for t in TARGETS:
    blob = resolve(t["chain"])
    wb = xlrd.open_workbook(file_contents=blob, on_demand=True)
    sh = wb.sheet_by_name(t["sheet"])
    ncols = min(sh.ncols, t["ncols"])
    st = {"rt_fail": 0, "repr_fail": 0, "max_rel": 0.0}
    for r in range(1, sh.nrows):
        for c in range(ncols):
            if sh.cell_type(r, c) != xlrd.XL_CELL_NUMBER:
                continue
            v = sh.cell_value(r, c)
            if not isinstance(v, float):
                continue
            if v.is_integer():
                txt = str(int(v))
            else:
                txt = "%.15g" % v
            try:
                back = float(txt)
            except Exception:
                back = None
            if back != v:
                n_rt_fail += 1
                st["rt_fail"] += 1
                rel = abs(back - v) / abs(v) if v else abs(back - v)
                ab = abs(back - v)
                if rel > worst_rel[0]:
                    worst_rel = (rel, (t["name"], r + 1, c + 1, v, txt))
                if ab > worst_abs[0]:
                    worst_abs = (ab, (t["name"], r + 1, c + 1, v, txt))
                if rel > st["max_rel"]:
                    st["max_rel"] = rel
            else:
                n_rt_exact += 1
            # would repr have preserved it
            if float(repr(v)) != v:
                n_repr_fail += 1
                st["repr_fail"] += 1
    per_table[t["name"]] = st

print("=== every numeric cell, all 12 xls ===")
print("  15g round-trip failures : %d" % n_rt_fail)
print("  15g round-trips exactly : %d" % n_rt_exact)
print("  repr round-trip failures  : %d" % n_repr_fail)
print()
print("  worst relative error: {:.3e}".format(worst_rel[0]))
if worst_rel[1]:
    n, r, c, v, txt = worst_rel[1]
    print("     %s r%d c%d  raw=%r  text=%r" % (n, r, c, v, txt))
print("  worst absolute error: {:.3e}".format(worst_abs[0]))
if worst_abs[1]:
    n, r, c, v, txt = worst_abs[1]
    print("     %s r%d c%d  raw=%r  text=%r" % (n, r, c, v, txt))
print()
print("per table, cells whose text does not parse back to the source float:")
for k, v in sorted(per_table.items(), key=lambda x: -x[1]["rt_fail"]):
    if v["rt_fail"]:
        print("  %-52s %6d   max_rel=%.2e  repr_fail=%d"
              % (k[:52], v["rt_fail"], v["max_rel"], v["repr_fail"]))
json.dump({"rt_fail": n_rt_fail, "rt_exact": n_rt_exact, "repr_fail": n_repr_fail,
           "worst_rel": worst_rel[0], "worst_abs": worst_abs[0],
           "per_table": per_table},
          open(WORK + "/out/numfmt-all.json", "w"), ensure_ascii=False, indent=1)
