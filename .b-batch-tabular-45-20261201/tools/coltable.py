r"""Print the affected columns keyed by both numbering conventions.

The earlier mismatch came from a label being off by one: xlrd is 0-based, the report
labelled positions as c+1, and a name read from the contract carried its own wNNN number.
Three numberings were in play at once, so this prints the two that matter side by side -
0-based index and 1-based column number - along with the header text read from the sheet
and the wNNN prefix inside that text. If all four agree the mapping is unambiguous.

Every affected column is resolved by reading its header from row 0 of the sheet itself,
never from a stored name.
"""
import io
import json
import os
import sys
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
print("sheet=%r  nrows=%d  ncols=%d" % (t["sheet"], sh.nrows, sh.ncols))
print()

# the scan stored 1-based column numbers in numfmt-cols.json
pc = json.load(open(WORK + "/out/numfmt-cols.json"))
print("idx0  col1   wnum   header(text from row 0)                         n     max_abs")
print("-" * 96)
for k in sorted(pc, key=lambda x: int(x)):
    col1 = int(k)
    idx0 = col1 - 1
    hdr = sh.cell_value(0, idx0)
    # the header text carries its own wNNN prefix; show it so a mismatch is visible
    wnum = ""
    for tok in str(hdr).split():
        if tok.lower().startswith("w") and tok[1:].isdigit():
            wnum = tok
            break
    print("%-5d %-6d %-6s %-50s %-5d %.2e"
          % (idx0, col1, wnum, str(hdr).strip()[:50], pc[k]["n"], pc[k]["max_abs"]))
print()
print("=== check: does the wNNN in the header equal col1 or something else? ===")
for k in sorted(pc, key=lambda x: int(x)):
    col1 = int(k)
    hdr = str(sh.cell_value(0, col1 - 1))
    wnum = ""
    for tok in hdr.split():
        if tok.lower().startswith("w") and tok[1:].isdigit():
            wnum = tok
            break
    print("  col1=%-4d header_w=%-6s  col1 - int(w) = %s"
          % (col1, wnum, col1 - int(wnum[1:]) if wnum else "n/a"))
print()
print("=== c58 / c57 area: header row vs data rows ===")
for col1 in (57, 58, 59, 60):
    idx0 = col1 - 1
    print("  col1=%-3d header=%r" % (col1, sh.cell_value(0, idx0)))
    vals = []
    types = set()
    for r in range(1, min(sh.nrows, 200)):
        types.add(sh.cell_type(r, idx0))
        if len(vals) < 3:
            vals.append(sh.cell_value(r, idx0))
    print("        first data rows: %r   types=%s" % (vals, sorted(types)))
