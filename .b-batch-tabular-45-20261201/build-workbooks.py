#!/usr/bin/env python3
r"""Read the 20 workbook objects and emit COPY payloads.

Reuses the reading approach proven in .tabular-probe-20261119/xls_probe.py -
xlrd for .xls, and the same nested-zip descent - because that combination already
had to cope with this corpus's offset-prefixed archives and case-varied member
names. The image is the pinned runtime-tabular-xls one; nothing is installed here.

What this adds over the probe: the probe reported structure, this produces values.
Three things it must get right, each of which has cost a previous box:

  * A cell is not a string. xlrd gives numbers as floats, dates as serials, blanks
    as BLANK/EMPTY with no value. Converting everything with str() turns 6 into
    "6.0" and a date into "45123.0". Numbers are rendered without a trailing .0
    when integral, dates are rendered as ISO from the workbook datemode, and blank
    cells become empty strings - the same preserve_not_null policy the text batch
    uses, so an empty cell and a missing cell stay distinguishable at column level.

  * Escaping is backslash-first. A value containing a backslash would otherwise
    corrupt the following TAB when COPY \" unescapes it.

  * A \N in the data means NULL to COPY. Since blank cells must load as empty
    string and not NULL, an all-NULL-looking value has to be escaped to \\N.

Mirror handling is not done here. This reads and hashes whatever is named in the
target list; the merge decision was made from (source sha256, worksheet) and is
recorded separately, so the two can be checked against each other.
"""
import hashlib
import io
import json
import os
import sys
import tempfile
import zipfile

import xlrd

SNAP = "/snap/2026-10-07-bootstrap"
WORK = "/work"
TARGETS = WORK + "/load-set.json"
OUT = WORK + "/out/workbook-payloads"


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


def open_zip(path_or_bytes):
    src = open(path_or_bytes, "rb") if isinstance(path_or_bytes, str) else io.BytesIO(path_or_bytes)
    try:
        return zipfile.ZipFile(src)
    except Exception:
        blob = src.read()
        idx = blob.rfind(b"PK\x05\x06")
        off = blob.rfind(b"PK\x03\x04", 0, idx) if idx >= 0 else -1
        if idx < 0 or off < 0:
            raise
        cut = max(0, off - 46)
        z = None
        while cut <= off and z is None:
            try:
                z = zipfile.ZipFile(io.BytesIO(blob[cut:]))
            except Exception:
                nxt = blob.find(b"PK\x03\x04", cut)
                cut = (nxt + 1) if nxt >= 0 and nxt < off else off + 1
        if z is None:
            raise
        return z


def materialize(chain):
    """Descend the ! separated chain, taking the longest leading prefix of the
    remaining path that exists as a member and opens as a zip."""
    segs = chain.split("!")
    blob = open(os.path.join(SNAP, segs[0]), "rb").read()
    if len(segs) == 1:
        return blob
    target = "/".join(segs[1:])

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
                inner = open_zip(data)
            except Exception:
                if rest:
                    continue
                return data
            return find(inner, rest) if rest else data
        raise KeyError("member not found: %r" % path)

    return find(open_zip(blob), target)


def esc(s):
    """Backslash first: COPY \" unescapes \\ before it looks at the next char."""
    return s.replace("\\", "\\\\").replace("\t", "\\t").replace("\n", "\\n").replace("\r", "\\r")


def cell_text(sh, r, c, datemode):
    """Render one cell as the text COPY will load."""
    t = sh.cell_type(r, c)
    if t in (xlrd.XL_CELL_EMPTY, xlrd.XL_CELL_BLANK):
        return ""
    v = sh.cell_value(r, c)
    if t == xlrd.XL_CELL_TEXT:
        return v if isinstance(v, str) else str(v)
    if t == xlrd.XL_CELL_NUMBER:
        if isinstance(v, float) and v.is_integer():
            return str(int(v))
        return repr(v) if not isinstance(v, float) else ("%.15g" % v)
    if t == xlrd.XL_CELL_DATE:
        # xlrd already resolves the serial against the workbook datemode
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


def main():
    targets = json.load(open(TARGETS))
    os.makedirs(OUT, exist_ok=True)
    contract = {}
    failures = []
    for t in targets:
        name = t["name"]
        rec = {"target_schema": t["target_schema"], "target_table": name,
               "source_chain": t["chain"], "sheet": t["sheet"]}
        try:
            blob = materialize(t["chain"])
            rec["source_bytes"] = len(blob)
            rec["source_sha256"] = hashlib.sha256(blob).hexdigest()

            wb = xlrd.open_workbook(file_contents=blob, on_demand=True)
            if t["sheet"] not in wb.sheet_names():
                raise KeyError("sheet %r not in %r" % (t["sheet"], wb.sheet_names()))
            sh = wb.sheet_by_name(t["sheet"])

            ncols_authority = t["ncols"]
            width = sh.ncols
            if width < ncols_authority:
                raise ValueError("sheet has %d cols, authority says %d"
                                 % (width, ncols_authority))

            # header on row 0 on this corpus; guard the assumption by counting
            # data_records_observed == nrows - 1 on all 15 xls in this batch, so
            # row 0 is the header and EVERY row after it is a record - blank rows
            # included. Blank rows here are section separators (Gazetteers.Beta has
            # 10, between '1 COUNTY-LEVEL' and '2 PREFECTURAL LEVEL' etc.), and the
            # authority counts them. Skipping them under-counts by 9-10 per table.
            rows = []
            widths = {}
            for r in range(1, sh.nrows):
                row = [cell_text(sh, r, c, wb.datemode) for c in range(ncols_authority)]
                rows.append(row)
                widths[len(row)] = widths.get(len(row), 0) + 1
            if len(widths) > 1:
                raise ValueError("ragged rows: %r" % widths)

            rec["header"] = [str(sh.cell_value(0, c)) for c in range(ncols_authority)]
            rec["rows_authority"] = t.get("rows_auth")
            rec["row_count"] = len(rows)
            rec["row_match"] = (t.get("rows_auth") in (None, len(rows)))
            rec["columns"] = ncols_authority
            rec["widths"] = widths
            rec["types"] = {}

            payload_rows = []
            types = [set() for _ in range(ncols_authority)]
            for row in rows:
                payload_rows.append("\t".join(
                    # esc() doubles backslashes first, so a value containing a
                    # backslash can never produce the two-character string \N and
                    # this branch is unreachable. It was tested against every field
                    # of all 22 payloads: no value reaches it, so writing esc(v)
                    # directly changes no output byte. Removing it keeps the next
                    # reader from assuming NULL has special handling here - it does
                    # not, and a real NULL is expressed by the COPY NULL marker.
                    esc(v) for v in row))
                for i, v in enumerate(row):
                    types[i].add("EMPTY" if v == "" else "VALUE")
            payload = ("\n".join(payload_rows) + "\n").encode("utf-8")

            path = os.path.join(OUT, name + ".payload.tsv")
            with open(path, "wb") as f:
                f.write(payload)
            rec["payload_bytes"] = len(payload)
            rec["payload_sha256"] = hashlib.sha256(payload).hexdigest()
            rec["types"] = [sorted(s) for s in types]
            if not rec["row_match"]:
                raise ValueError("row count %d != authority %r"
                                 % (len(rows), t.get("rows_auth")))
            rec["ok"] = True
        except Exception as e:
            rec["ok"] = False
            rec["error"] = "%s: %s" % (type(e).__name__, e)
            failures.append(name)
        contract[name] = rec

    ok = [n for n, r in contract.items() if r.get("ok")]
    print("WORKBOOKS_OK=%d FAILED=%d" % (len(ok), len(failures)))
    for n in failures:
        print("  FAIL %-58s %s" % (n, contract[n]["error"]))
    print("TOTAL_ROWS=%d" % sum(contract[n]["row_count"] for n in ok))
    for n in sorted(ok):
        r = contract[n]
        print("  %-58s %-6s rows=%-6d cols=%-4d bytes=%d"
              % (n, r["sheet"][:6], r["row_count"], r["columns"], r["payload_bytes"]))

    json.dump(contract, open(WORK + "/out/workbook-contract.json", "w"),
              ensure_ascii=False, indent=1)
    print("\nwrote /work/workbook-contract.json")
    return 0 if not failures else 4


if __name__ == "__main__":
    sys.exit(main())