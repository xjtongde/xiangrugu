r"""Look at the exact edges of the five TSV sources.

Row counts came out one higher than the authority everywhere, which is the header, and
two files showed two distinct field counts per row. Those two facts decide how the file
must be read:

  * a header row means data_rows = lines - 1, matching data_records_observed
  * a differing field count could mean a ragged last line (a missing trailing
    delimiter, which is normal) or genuine mid-file raggedness (which is not)

It prints the first and last lines with their field counts and repr, so the difference
between a missing trailing delimiter and a malformed row is visible rather than guessed.
"""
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
    counts = {}
    for ln in lines:
        n = len(ln.rstrip("\r").split(d))
        counts[n] = counts.get(n, 0) + 1
    print("=== %s ===" % t["name"])
    print("  authority rows=%d cols=%d  |  lines=%d  field-count histogram=%s"
          % (t["rows_auth"], t["ncols"], len(lines), dict(sorted(counts.items()))))
    print("  header  (%2d fields): %r" % (len(lines[0].rstrip("\r").split(d)),
                                          lines[0].rstrip("\r")[:150]))
    print("  row 1   (%2d fields): %r" % (len(lines[1].rstrip("\r").split(d)),
                                          lines[1].rstrip("\r")[:150]))
    last = lines[-1].rstrip("\r")
    print("  last    (%2d fields): %r" % (len(last.split(d)), last[:150]))
    print("  lines - 1 = %d  vs authority %d  -> %s"
          % (len(lines) - 1, t["rows_auth"],
             "MATCH" if len(lines) - 1 == t["rows_auth"] else "MISMATCH"))
    # which rows deviate from the modal width
    modal = max(counts, key=counts.get)
    devs = [i for i, ln in enumerate(lines) if len(ln.rstrip("\r").split(d)) != modal]
    print("  rows with width != %d : %d %s"
          % (modal, len(devs), devs[:8]))
    print()
