#!/usr/bin/env python3
"""Read .xlsx and .ods with the standard library only, then emit COPY payloads.

Why this exists: the pinned xls image has xlrd 2.0.2 and nothing else, and no other
xiangrugu image has openpyxl/odf/lxml either. The box forbids installing packages or
rebuilding images, so these two carriers are read from their zip+XML structure using
zipfile and xml.etree. Every table is cross-checked against the authority's
data_records_observed and columns, so a parser defect shows up as a count mismatch
rather than as a quietly wrong load.

Row policy comes from the lead's ruling: data_records_observed == nrows - 1, with
row 0 as the header and EVERY remaining row - including wholly blank ones - a record.
Blank rows in this corpus are section separators (e.g. Gazetteers.Beta) and the
authority counts them, so they are emitted as rows of empty strings, not skipped.
An earlier version of this reader skipped them and under-counted by 9-10.

Three ODS hazards, each of which has a specific handling here:

  number-rows-repeated  A trailing run of blank rows is stored once with a huge
                        repeat count - MajorChinaPeriods carries 1,048,522 for a
                        single blank row. Expanding that in memory is the OOM that
                        killed the first attempt. Blank repeats are therefore capped
                        at the authority's row count, and only blank ones: a repeated
                        NON-blank row would be a real data row and still expands.

  number-columns-repeated  A run of identical cells stored once. Must be expanded or
                        later columns shift left. Capped for the same reason.

  covered-table-cell    Placeholder for a merged cell's covered positions. Counts as
                        an empty cell so column positions stay aligned.

xlsx hazards: t="s" shared-string indices, t="inlineStr" inline values, rich-text
<rPh> phonetic runs (skipped - they are annotations, not values), and omitted empty
cells (so position comes from the r="A1" reference, never from iteration order).
"""
import hashlib
import io
import json
import os
import sys
import zipfile
import xml.etree.ElementTree as ET

SNAP = "/snap/2026-10-07-bootstrap"
WORK = "/work"
OUT = WORK + "/out/xlsx-ods-payloads"

NS_X = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
NS_R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
NS_TABLE = "urn:oasis:names:tc:opendocument:xmlns:table:1.0"
NS_TEXT = "urn:oasis:names:tc:opendocument:xmlns:text:1.0"
NS_OFFICE = "urn:oasis:names:tc:opendocument:xmlns:office:1.0"

# A blank run is padding, not content. Cap it so one stored row cannot become a
# million in memory; the authority row count is the ceiling we actually need.
BLANK_REPEAT_CAP = 4096
COL_REPEAT_CAP = 4096


def resolve(chain):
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
        raise KeyError("member not found: %r" % path)

    return find(zipfile.ZipFile(io.BytesIO(blob)), target)


def esc(s):
    return s.replace("\\", "\\\\").replace("\t", "\\t").replace("\n", "\\n").replace("\r", "\\r")


def col_index(ref):
    n = 0
    for ch in ref:
        if ch.isalpha():
            n = n * 26 + (ord(ch.upper()) - ord("A") + 1)
        else:
            break
    return max(0, n - 1)


def read_xlsx(blob, sheet_name):
    stats = {"shared_strings": 0, "inline_str": 0, "rph_skipped": 0, "omitted_cells": 0}
    z = zipfile.ZipFile(io.BytesIO(blob))

    shared = []
    if "xl/sharedStrings.xml" in z.namelist():
        root = ET.fromstring(z.read("xl/sharedStrings.xml"))
        for si in root.findall("{%s}si" % NS_X):
            # <rPh> holds phonetic annotation; skip it, it is not the cell value
            rph = [e for e in si if e.tag == "{%s}rPh" % NS_X]
            stats["rph_skipped"] += len(rph)
            parts = []

            def walk(node):
                for ch in node:
                    if ch.tag == "{%s}rPh" % NS_X:
                        continue
                    if ch.tag == "{%s}t" % NS_X:
                        parts.append(ch.text or "")
                    else:
                        walk(ch)
            walk(si)
            shared.append("".join(parts))
        stats["shared_strings"] = len(shared)

    wb = ET.fromstring(z.read("xl/workbook.xml"))
    rels = ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))
    rel_by_id = {r.get("Id"): r.get("Target") for r in rels}
    sheets = {}
    for sh in wb.findall("{%s}sheets/{%s}sheet" % (NS_X, NS_X)):
        tgt = rel_by_id.get(sh.get("{%s}id" % NS_R), "")
        if not tgt:
            continue
        path = tgt.lstrip("/") if tgt.startswith("/") else (tgt if tgt.startswith("xl/") else "xl/" + tgt)
        sheets[sh.get("name")] = path
    if sheet_name not in sheets:
        raise KeyError("sheet %r not in %r" % (sheet_name, list(sheets)))

    root = ET.fromstring(z.read(sheets[sheet_name]))
    rows = []
    for row in root.iter("{%s}row" % NS_X):
        cells = {}
        position = 0
        for c in row.findall("{%s}c" % NS_X):
            ref = c.get("r") or ""
            idx = col_index(ref) if ref else position
            if ref:
                # an omitted <c> between refs is an empty cell; account for it
                stats["omitted_cells"] += max(0, idx - position) if idx > position else 0
            position = idx + 1
            t = c.get("t")
            if t == "inlineStr":
                stats["inline_str"] += 1
                parts = []

                def walki(node):
                    for ch in node:
                        if ch.tag == "{%s}rPh" % NS_X:
                            continue
                        if ch.tag == "{%s}t" % NS_X:
                            parts.append(ch.text or "")
                        else:
                            walki(ch)
                walki(c)
                val = "".join(parts)
            else:
                v = c.find("{%s}v" % NS_X)
                raw = (v.text if v is not None else "") or ""
                if t == "s":
                    val = shared[int(raw)] if raw != "" else ""
                else:
                    val = raw
            cells[idx] = val
        width = (max(cells) + 1) if cells else 0
        rows.append([cells.get(i, "") for i in range(width)])
    return rows, sheets, stats


def read_ods(blob, sheet_name, ncols):
    stats = {"row_repeat_expanded": 0, "row_repeat_capped": 0,
             "col_repeat_expanded": 0, "col_repeat_capped": 0, "covered_cells": 0}
    z = zipfile.ZipFile(io.BytesIO(blob))
    root = ET.fromstring(z.read("content.xml"))
    tables = {t.get("{%s}name" % NS_TABLE): t for t in root.iter("{%s}table" % NS_TABLE)}
    if sheet_name not in tables:
        raise KeyError("sheet %r not in %r" % (sheet_name, list(tables)))
    tbl = tables[sheet_name]

    rows = []
    for tr in tbl.findall("{%s}table-row" % NS_TABLE):
        rep_r = int(tr.get("{%s}number-rows-repeated" % NS_TABLE) or 1)
        row = []
        for tc in tr:
            tag = tc.tag
            if tag == "{%s}covered-table-cell" % NS_TABLE:
                stats["covered_cells"] += 1
                rep_c = int(tc.get("{%s}number-columns-repeated" % NS_TABLE) or 1)
                # padding beyond the authority width can never be a real column
                rep_c = min(rep_c, COL_REPEAT_CAP, max(0, ncols - len(row)))
                row.extend([""] * rep_c)
                continue
            if tag != "{%s}table-cell" % NS_TABLE:
                continue
            rep_c = int(tc.get("{%s}number-columns-repeated" % NS_TABLE) or 1)
            vt = tc.get("{%s}value-type" % NS_OFFICE)
            if vt == "string":
                # Collect paragraph text by element tag, in document order:
                # <text:p> is a line, <text:s c="n"/> a run of n spaces,
                # <text:span> an inline style wrapper whose children are text.
                paras = []
                for p_el in tc.iter("{%s}p" % NS_TEXT):
                    buf = []

                    def walkp(node):
                        if node.text:
                            buf.append(node.text)
                        for ch in node:
                            tag = ch.tag
                            if tag == "{%s}s" % NS_TEXT:
                                buf.append(" " * int(ch.get("{%s}c" % NS_TEXT) or 1))
                            elif tag == "{%s}tab" % NS_TEXT:
                                buf.append("\t")
                            elif tag == "{%s}line-break" % NS_TEXT:
                                buf.append("\n")
                            else:
                                walkp(ch)
                            if ch.tail:
                                buf.append(ch.tail)
                    walkp(p_el)
                    paras.append("".join(buf))
                val = "\n".join(paras) if paras else ""
            elif vt in ("float", "currency", "percentage"):
                val = tc.get("{%s}value" % NS_OFFICE) or ""
            elif vt == "boolean":
                val = "TRUE" if tc.get("{%s}boolean-value" % NS_OFFICE) == "true" else "FALSE"
            elif vt == "date":
                val = tc.get("{%s}date-value" % NS_OFFICE) or ""
            elif vt == "time":
                val = tc.get("{%s}time-value" % NS_OFFICE) or ""
            else:
                val = ""
            if rep_c > 1:
                if val == "":
                    if rep_c > COL_REPEAT_CAP:
                        stats["col_repeat_capped"] += 1
                        rep_c = COL_REPEAT_CAP
                    else:
                        stats["col_repeat_expanded"] += 1
                else:
                    stats["col_repeat_expanded"] += 1
            # A blank run past the authority width is spreadsheet padding: xlsx/ods
            # writers leave a trailing cell repeated ~1000x with no value-type. Only
            # blank padding is clipped; a repeated NON-blank cell is real data.
            if val == "":
                rep_c = min(rep_c, COL_REPEAT_CAP, max(0, ncols - len(row)))
            row.extend([val] * rep_c)

        if rep_r > 1:
            blank = all(x == "" for x in row)
            if blank:
                # A blank run is trailing padding. One stored row here carries a
                # repeat count in the million; expanding it is the OOM. Keep a
                # bounded number so section gaps survive but memory does not blow.
                if rep_r > BLANK_REPEAT_CAP:
                    stats["row_repeat_capped"] += 1
                    rep_r = BLANK_REPEAT_CAP
            else:
                stats["row_repeat_expanded"] += 1
        for _ in range(rep_r):
            rows.append(list(row))
    return rows, tables, stats


def main():
    spec = json.load(open(WORK + "/odf-targets.json"))
    os.makedirs(OUT, exist_ok=True)
    contract = {}
    failures = []
    for t in spec:
        name = t["name"]
        rec = {"carrier": t["carrier"], "target_schema": "harv", "target_table": name,
               "source_chain": t["chain"], "sheet": t["sheet"],
               "rows_authority": t["rows_auth"], "cols_authority": t["ncols"]}
        try:
            blob = resolve(t["chain"])
            rec["source_bytes"] = len(blob)
            rec["source_sha256"] = hashlib.sha256(blob).hexdigest()
            if t["carrier"] == "xlsx":
                rows, sheets, stats = read_xlsx(blob, t["sheet"])
            else:
                rows, sheets, stats = read_ods(blob, t["sheet"], t["ncols"])
            rec["parser_stats"] = stats
            rec["tables_in_container"] = list(sheets)[:8]

            # Drop only trailing wholly-blank rows: those are container padding past
            # the last record. Interior blank rows are records and must survive.
            while rows and all(x == "" for x in rows[-1]):
                rows.pop()

            ncols = t["ncols"]
            widths = sorted({len(r) for r in rows})
            rec["parsed_rows_incl_header"] = len(rows)
            rec["widths"] = widths

            if not rows:
                raise ValueError("no rows parsed")
            # Row 0 of the physical sheet is the header and is NOT a record:
            # data_records_observed == nrows - 1 across all 15 xls, so the header
            # is excluded and every row after it counts, blank ones included.
            rec["header"] = rows[0] if rows else []
            data = rows[1:]
            rec["first_row_nonempty"] = any(x != "" for x in data[0]) if data else False
            rec["last_row_nonempty"] = any(x != "" for x in data[-1]) if data else False

            # Pad short rows to the authority width, refuse long ones: a row wider
            # than the authority means the column split went wrong.
            padded = []
            for r in data:
                if len(r) > ncols:
                    raise ValueError("row wider than authority: %d > %d" % (len(r), ncols))
                padded.append(r + [""] * (ncols - len(r)))

            payload_rows = []
            for r in padded:
                payload_rows.append("\t".join(
                    # esc() doubles backslashes first, so this branch cannot be
                    # reached with any input; see build-workbooks.py for the test
                    # and the reason it is written out plainly.
                    esc(v) for v in r))
            payload = ("\n".join(payload_rows) + "\n").encode("utf-8")
            path = os.path.join(OUT, name + ".payload.tsv")
            with open(path, "wb") as f:
                f.write(payload)
            rec["payload_bytes"] = len(payload)
            rec["payload_sha256"] = hashlib.sha256(payload).hexdigest()
            rec["parsed_rows"] = len(data)
            rec["row_match"] = (len(data) == t["rows_auth"])
            rec["col_match"] = (len(padded) == 0) or all(len(r) == ncols for r in padded)
            rec["ok"] = True
        except Exception as e:
            rec["ok"] = False
            rec["error"] = "%s: %s" % (type(e).__name__, e)
            failures.append(name)
        contract[name] = rec

    ok = [n for n, r in contract.items() if r.get("ok")]
    print("PARSED_OK=%d FAILED=%d" % (len(ok), len(failures)))
    print("%-58s %-5s %8s %8s %5s %s" % ("table", "carr", "auth", "parsed", "cols", "match"))
    bad = []
    for n in sorted(contract):
        r = contract[n]
        if not r.get("ok"):
            print("  %-58s FAIL %s" % (n, r["error"]))
            continue
        m = "OK" if r["row_match"] else "ROW_MISMATCH"
        if not r["row_match"]:
            bad.append(n)
        print("  %-58s %-5s %8d %8d %5d %s"
              % (n, r["carrier"], r["rows_authority"], r["parsed_rows"], r["cols_authority"], m))
    print()
    print("--- parser stats ---")
    for n in sorted(contract):
        r = contract[n]
        if r.get("ok"):
            print("  %-58s %s" % (n, json.dumps(r["parser_stats"], ensure_ascii=False)))
    json.dump(contract, open(OUT + "/../xlsx-ods-contract.json", "w"), ensure_ascii=False, indent=1)
    print("\nROW_MISMATCH=%d %s" % (len(bad), bad))
    return 0 if (not failures and not bad) else 4


if __name__ == "__main__":
    sys.exit(main())