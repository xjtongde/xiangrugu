r"""Record exactly which columns and rows the round-trip failures occupy.

The verdict leans on the claim that every affected cell is a physical measurement where a
1e-14 difference is unresolvable. That claim is only safe if the set of affected columns is
known completely, so this walks every numeric cell of the affected table rather than the
sample the scan retained, and tallies failures per column.

The column names come from the frozen contract, so the report describes the same names
that will be created in the database.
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
ncols = min(sh.ncols, t["ncols"])

per_col = {}
for r in range(1, sh.nrows):
    for c in range(ncols):
        if sh.cell_type(r, c) != xlrd.XL_CELL_NUMBER:
            continue
        v = sh.cell_value(r, c)
        if not isinstance(v, float):
            continue
        txt = str(int(v)) if v.is_integer() else "%.15g" % v
        if float(txt) != v:
            d = per_col.setdefault(c + 1, {"n": 0, "max_abs": 0.0, "max_rel": 0.0,
                                           "sample_raw": v, "sample_text": txt})
            d["n"] += 1
            ab = abs(float(txt) - v)
            rel = ab / abs(v) if v else ab
            if ab > d["max_abs"]:
                d["max_abs"] = ab
            if rel > d["max_rel"]:
                d["max_rel"] = rel

print("columns with round-trip failures: %d" % len(per_col))
print("total cells: %d" % sum(v["n"] for v in per_col.values()))
print()
for c in sorted(per_col):
    d = per_col[c]
    print("  c%-4d n=%-5d max_abs=%.2e max_rel=%.2e"
          % (c, d["n"], d["max_abs"], d["max_rel"]))
json.dump({str(k): v for k, v in per_col.items()},
          open(WORK + "/out/numfmt-cols.json", "w"), ensure_ascii=False, indent=1)
