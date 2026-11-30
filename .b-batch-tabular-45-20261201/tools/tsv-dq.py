r"""What does the doubled quote actually mean in these files?

The scan found rows containing "" in every row of three files and none in two others. That
split is suspicious on its own: either the quote is being escaped by doubling (a real
character in the value) or "" is just an empty quoted field, which is not an escape at all
and appears wherever a value is absent.

Mixing those two up changes stored values, so each occurrence is classified by looking at
where it sits: "" between delimiters or at a field edge is an empty field, while "" inside
quoted text is an escaped quote.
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
    lines = [l for l in text.split("\n") if l]
    rows = list(csv.reader(io.StringIO(text, newline=""), delimiter=d, quotechar='"'))
    if rows and rows[-1] == []:
        rows.pop()

    # classify every "" occurrence by its context in the raw line
    embedded_quote = 0     # "" inside a quoted span  -> real escaped quote
    empty_field = 0        # "" as a whole field      -> just an empty value
    seen_example = []
    for ln in lines[1:]:
        i = 0
        while True:
            j = ln.find('""', i)
            if j < 0:
                break
            prev_ch = ln[j - 1] if j > 0 else ""
            next_ch = ln[j + 2] if j + 2 < len(ln) else ""
            if prev_ch == d or prev_ch == "":
                empty_field += 1
            else:
                embedded_quote += 1
                if len(seen_example) < 3:
                    seen_example.append((j, ln[max(0, j - 40):j + 40]))
            i = j + 2

    # how many parsed fields actually contain a quote character
    fields_with_quote = sum(1 for r in rows[1:] for f in r if '"' in f)

    print("=== %s ===" % t["name"])
    print("  rows=%d cols=%d" % (len(rows) - 1, t["ncols"]))
    print("  \"\" occurrences: %d total" % (empty_field + embedded_quote))
    print("     as empty field \"\":  %d" % empty_field)
    print("     as escaped quote  :  %d" % embedded_quote)
    print("  parsed fields containing a quote char: %d" % fields_with_quote)
    for j, ctx in seen_example:
        print("     at %d: %r" % (j, ctx))
    print()
