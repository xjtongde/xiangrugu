#!/usr/bin/env python3
"""Check whether byte-identical workbooks also read back to identical rows.

Source sha256 equality proves the bytes match. It does not prove the two files read
to the same row sequence, because the reading path differs per carrier: an .xls goes
through xlrd's BIFF parser, an .xlsx through its OOXML parser, and .ods through the
OpenDocument path. A reader could in principle order, trim, or coerce differently.

carrier_compare.json already records one real case where the bytes differ and the
rows differ (manshu, row_order_differs=true), and one where the bytes differ and
cells differ (mcp). Neither covers the xlsx pairs in this batch, so the question
"same bytes, different rows?" was never asked of them. This asks it directly.

For each group named in --groups: read every member through the same reader the
loader will use, render every cell to the same text the payload will carry, then
compare the rendered row sequences in order and as multisets. Reporting both
matters: order-equal is the strong claim, and a multiset-equal-but-order-different
result would mean merging would LOSE row order even though no value is lost.
"""
import hashlib
import json
import sys

import xlrd

SNAP = "/snap/2026-10-07-bootstrap"
WORK = "/work"


def load_group_table():
    return json.load(open(WORK + "/groups.json"))


def materialize(chain):
    import io
    import os
    import zipfile
    segs = chain.split("!")
    blob = open(os.path.join(SNAP, segs[0]), "rb").read()
    if len(segs) == 1:
        return blob
    target = "/".join(segs[1:])

    def find_member(names, path):
        if path in names:
            return path
        ex = [n for n in names if n.endswith("/" + path) or n == path]
        if ex:
            return ex[0]
        ci = [n for n in names if n.lower() == path.lower()]
        if ci:
            return ci[0]
        cits = [n for n in names if n.replace("\\", "/").lower().endswith("/" + path.lower())]
        return cits[0] if cits else None

    def find(z, path):
        hit = find_member(z.namelist(), path)
        if hit is not None:
            return z.read(hit)
        parts = path.split("/")
        for i in range(len(parts), 0, -1):
            pre = "/".join(parts[:i])
            hit = find_member(z.namelist(), pre)
            if hit is None:
                continue
            data = z.read(hit)
            rest = "/".join(parts[i:])
            try:
                inner = zipfile.ZipFile(io.BytesIO(data))
            except Exception:
                if rest:
                    continue
                return data
            return find(inner, rest) if rest else data
        raise KeyError(path)

    return find(zipfile.ZipFile(io.BytesIO(blob)), target)


def cell_text(sh, r, c, datemode):
    t = sh.cell_type(r, c)
    if t in (xlrd.XL_CELL_EMPTY, xlrd.XL_CELL_BLANK):
        return ""
    v = sh.cell_value(r, c)
    if t == xlrd.XL_CELL_TEXT:
        return v if isinstance(v, str) else str(v)
    if t == xlrd.XL_CELL_NUMBER:
        if isinstance(v, float) and v.is_integer():
            return str(int(v))
        return "%.15g" % v if isinstance(v, float) else str(v)
    if t == xlrd.XL_CELL_DATE:
        try:
            y, m, d, hh, mm, ss = xlrd.xldate_as_tuple(v, datemode)
        except Exception:
            return repr(v)
        if (hh, mm, ss) == (0, 0, 0):
            return "%04d-%02d-%02d" % (y, m, d)
        return "%04d-%02d-%02dT%02d:%02d:%02d" % (y, m, d, hh, mm, ss)
    if t == xlrd.XL_CELL_BOOLEAN:
        return "TRUE" if v else "FALSE"
    if t == xlrd.XL_CELL_ERROR:
        return "#ERROR"
    return "" if v is None else str(v)


def render(chain, sheet, ncols):
    blob = materialize(chain)
    wb = xlrd.open_workbook(file_contents=blob, on_demand=True)
    sh = wb.sheet_by_name(sheet)
    width = min(sh.ncols, ncols) if ncols else sh.ncols
    rows = []
    for r in range(1, sh.nrows):
        row = tuple(cell_text(sh, r, c, wb.datemode) for c in range(width))
        if all(x == "" for x in row):
            continue
        rows.append(row)
    return rows, hashlib.sha256(blob).hexdigest(), sh.nrows, sh.ncols


def main():
    groups = load_group_table()
    results = []
    for gname, members in groups.items():
        print("\n=== %s (%d members) ===" % (gname, len(members)))
        rendered = []
        for m in members:
            try:
                rows, sha, nrows, ncols = render(m["chain"], m["sheet"], m["ncols"])
                rendered.append({"name": m["name"], "rows": rows, "sha": sha,
                                 "nrows": nrows, "ncols": ncols})
                print("  %-56s nrows=%-6d ncols=%-4d datarows=%d"
                      % (m["name"], nrows, ncols, len(rows)))
            except Exception as e:
                print("  %-56s ERROR %s: %s" % (m["name"], type(e).__name__, e))
                rendered.append({"name": m["name"], "error": str(e)})
        if any("rows" not in r for r in rendered):
            results.append({"group": gname, "verdict": "READ_ERROR"})
            continue
        base = rendered[0]
        sha_equal = all(r["sha"] == base["sha"] for r in rendered)
        ordered_equal = all(r["rows"] == base["rows"] for r in rendered)
        digests = [hashlib.sha256(
            "\x1e".join("\x1f".join(row) for row in r["rows"]).encode("utf-8")).hexdigest()
            for r in rendered]
        digest_equal = len(set(digests)) == 1
        # multiset comparison: same rows, any order
        ms = [sorted(r["rows"]) for r in rendered]
        multiset_equal = all(x == ms[0] for x in ms)
        print("  src_sha_equal      = %s" % sha_equal)
        print("  value_digest_equal = %s" % digest_equal)
        print("  ordered_equal      = %s" % ordered_equal)
        print("  multiset_equal     = %s" % multiset_equal)
        if digest_equal and not ordered_equal:
            print("  !! same values, DIFFERENT ROW ORDER - merging would lose order")
        verdict = ("IDENTICAL" if (sha_equal and ordered_equal and digest_equal)
                   else "ORDER_DIFFERS" if (digest_equal and not ordered_equal)
                   else "VALUES_DIFFER")
        print("  VERDICT: %s" % verdict)
        results.append({"group": gname, "verdict": verdict,
                        "sha_equal": sha_equal, "digest_equal": digest_equal,
                        "ordered_equal": ordered_equal, "multiset_equal": multiset_equal,
                        "digests": digests,
                        "members": [r["name"] for r in rendered]})
    json.dump(results, open(WORK + "/order-check.json", "w"), ensure_ascii=False, indent=1)
    bad = [r for r in results if r["verdict"] != "IDENTICAL"]
    print("\nGROUPS=%d  ALL_IDENTICAL=%s" % (len(results), not bad))
    for r in bad:
        print("  NOT IDENTICAL: %s -> %s" % (r["group"], r["verdict"]))
    return 0 if not bad else 5


if __name__ == "__main__":
    sys.exit(main())