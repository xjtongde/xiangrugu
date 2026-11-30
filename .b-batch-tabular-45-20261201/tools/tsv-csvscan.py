r"""Rescan the five TSV sources with csv.reader, and check quote-escaping.

The earlier scan split on the delimiter with str.split, which ignores quoting. Values
like "41,376" are quoted precisely because they contain the delimiter, so split invented
an extra column on three rows per file. csv.reader is the authority on how these files
are to be parsed, so the column distribution is recomputed with it.

The quote character deserves its own check: if the source escapes a quote by doubling it
(""), csv.reader maps that to a single quote, which is correct CSV and would silently
differ from a naive parse. Counting rows that contain a doubled quote says whether that
path is exercised at all in this data.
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


report = []
for t in json.load(open(WORK + "/tsv-targets.json")):
    blob = resolve(t["chain"])
    text = blob.decode(t["encoding"])
    rows = list(csv.reader(io.StringIO(text, newline=""), delimiter=t["delimiter"],
                           quotechar='"'))
    if rows and rows[-1] == []:
        rows.pop()
    widths = {}
    for r in rows[1:]:
        widths[len(r)] = widths.get(len(r), 0) + 1
    hdr_width = len(rows[0])
    dq = sum(1 for ln in text.split("\n") if '""' in ln)
    embedded = sum(1 for r in rows for f in r if t["delimiter"] in f)

    print("=== %s ===" % t["name"])
    print("  authority cols=%-3d rows=%-6d" % (t["ncols"], t["rows_auth"]))
    print("  csv.reader: header=%d cols, data rows=%d" % (hdr_width, len(rows) - 1))
    print("  data row width distribution: %s" % dict(sorted(widths.items())))
    print("  rows containing \"\" escape   : %d" % dq)
    print("  fields containing the delimiter: %d" % embedded)
    print("  rows-1 == authority : %s" % (len(rows) - 1 == t["rows_auth"]))
    print("  single width == authority : %s"
          % (list(widths.keys()) == [t["ncols"]]))
    print()
    report.append({"name": t["name"], "rows": len(rows) - 1, "hdr": hdr_width,
                   "widths": widths, "dq_rows": dq, "embedded_delim": embedded,
                   "rows_ok": len(rows) - 1 == t["rows_auth"],
                   "widths_ok": list(widths.keys()) == [t["ncols"]]})

json.dump(report, open(WORK + "/out/tsv-csvscan.json", "w"), ensure_ascii=False, indent=1)
print("ALL SINGLE WIDTH AND CORRECT ROW COUNT"
      if all(r["rows_ok"] and r["widths_ok"] for r in report) else "ANOMALIES PRESENT")
