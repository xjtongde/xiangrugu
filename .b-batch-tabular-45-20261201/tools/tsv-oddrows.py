r"""What are the three rows that carry one more field than the authority?

Three of the five files have exactly three consecutive rows with an extra field, at
roughly the same place in each. Before choosing a load strategy, the raw bytes have to be
read: an unquoted comma inside a value, a stray delimiter, and a genuine extra column are
three different problems with three different correct answers, and guessing between them
would corrupt data.

The number of quote characters per row is printed too, because an odd count points at an
unterminated quoted field - which would make the row longer without the source data
being wrong at all.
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


for t in json.load(open(WORK + "/tsv-targets.json")):
    blob = resolve(t["chain"])
    text = blob.decode(t["encoding"])
    d = t["delimiter"]
    lines = text.split("\n")
    while lines and lines[-1] == "":
        lines.pop()
    ncols = t["ncols"]

    bad = [(i + 1, ln) for i, ln in enumerate(lines)
           if len(ln.rstrip("\r").split(d)) != ncols and i > 0]
    if not bad:
        continue
    print("=" * 78)
    print(t["name"])
    print("=" * 78)
    print("  authority cols=%d  rows=%d" % (ncols, t["rows_auth"]))
    for lineno, rawline in bad:
        raw = rawline.rstrip("\r")
        parts = raw.split(d)
        print("\n  line %d: %d fields (authority %d), quotes=%d (even=%s)"
              % (lineno, len(parts), ncols, raw.count('"'), raw.count('"') % 2 == 0))
        print("    raw[:220] = %r" % raw[:220])
        # where does the count diverge from a well-formed row
        good = lines[lineno - 1].rstrip("\r").split(d) if lineno - 1 < len(lines) else []
        print("    field counts around: prev=%d this=%d next=%d"
              % (len(lines[lineno - 2].rstrip("\r").split(d)) if lineno >= 2 else -1,
                 len(parts),
                 len(lines[lineno].rstrip("\r").split(d)) if lineno < len(lines) else -1))
        # csv module view
        try:
            row = next(csv.reader([raw], delimiter=d))
            print("    csv module sees %d fields (even/odd quotes hint above)" % len(row))
            for i, f in enumerate(row):
                if d in f:
                    print("       field %d CONTAINS delimiter: %r" % (i, f[:60]))
        except Exception as e:
            print("    csv module raised %s: %s" % (type(e).__name__, e))
    print()
