r"""Does csv parsing place 41,376 in the same column position as a normal row?

The odd rows parse to the authority's column count under the csv module, but being the
right length is not the same as being right: a count can match while values sit one
column off. The check is positional - take neighbouring well-formed rows of the same
file, show what each column holds there, and see which column of the odd row carries
41,376. If it lands in the column whose neighbouring values look like the same kind of
field, the parse is correct; if it lands one off, the csv result is coincidentally the
right length and must not be trusted.
"""
import csv
import io
import json
import os
import zipfile

SNAP = "/snap/2026-10-07-bootstrap"
WORK = "/work"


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


t = [x for x in json.load(open(WORK + "/tsv-targets.json"))
     if x["name"].startswith("v4_time_cnty_pts_txt")][0]
blob = resolve(t["chain"])
text = blob.decode(t["encoding"])
lines = [l.rstrip("\r") for l in text.split("\n") if l.strip()]
d = t["delimiter"]
ncols = t["ncols"]

print("file: %s   authority cols=%d  delim=%r" % (t["name"], ncols, d))
print()

# the header tells us what each column is called
hdr = next(csv.reader([lines[0]], delimiter=d))
print("header (%d cols):" % len(hdr))
for i, h in enumerate(hdr, 1):
    print("  col %2d  %s" % (i, h))
print()

def show(lineno, label):
    raw = lines[lineno - 1]
    row = next(csv.reader([raw], delimiter=d))
    print("%s (line %d) -> %d fields" % (label, lineno, len(row)))
    for i, v in enumerate(row, 1):
        mark = "  <== 41,376 here" if v == "41,376" else ""
        print("   col %2d  %-28r%s" % (i, v[:26], mark))
    print()

show(1092, "well-formed neighbour ABOVE")
show(1094, "the ODD row")
show(1096, "well-formed neighbour BELOW")
