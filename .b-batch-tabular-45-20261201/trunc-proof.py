"""Prove the ODS row-repeat truncation only ever touches blank runs.

The concern: a parser that caps number-rows-repeated could silently drop real data
rows if the repeated row had content. This walks every table-row element in the
three ODS files, computes whether the row is non-empty, and reports exactly which
element was truncated and why. A repeated NON-blank row must show repeat=1.
"""
import io, os, zipfile
import xml.etree.ElementTree as ET

SNAP = "/snap/2026-10-07-bootstrap"
NS_T = "urn:oasis:names:tc:opendocument:xmlns:table:1.0"
NS_O = "urn:oasis:names:tc:opendocument:xmlns:office:1.0"
NS_TX = "urn:oasis:names:tc:opendocument:xmlns:text:1.0"
CAP = 4096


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


def row_text(tc):
    parts = []
    for p in tc.iter("{%s}p" % NS_TX):
        parts.append("".join(p.itertext()))
    return "".join(parts)


FILES = [
    ("majorchinaperiods", "chgis-v6/China_Periods_ReignDates.zip!MajorChinaPeriods_Lex_2015-12-21.ods", "Sheet1"),
    ("ngia_dsg", "harvard-full/doi_10_7910/DVN/I4UIKV/ngia_dsg_codes_2017-03-15.zip!ngia_dsg_codes_2017-03-15.ods", "ngia_dsg_codes_2017-03-15"),
    ("manshu_ods", "harvard-full/doi_10_7910/DVN/M7WEFY/Manshu_200K_index_SHP.zip!Manshu_Index_Stanford_links.ods", "Sheet1"),
]

for tag, chain, sheet in FILES:
    blob = resolve(chain)
    root = ET.fromstring(zipfile.ZipFile(io.BytesIO(blob)).read("content.xml"))
    tbl = None
    for t in root.iter("{%s}table" % NS_T):
        if t.get("{%s}name" % NS_T) == sheet:
            tbl = t
            break
    trs = tbl.findall("{%s}table-row" % NS_T)
    print("=== %s  (sheet %r) ===" % (tag, sheet))
    print("  row elements in XML: %d" % len(trs))
    expanded_before = sum(int(tr.get("{%s}number-rows-repeated" % NS_T) or 1) for tr in trs)
    print("  sum(number-rows-repeated) = expanded rows BEFORE cap: %d" % expanded_before)
    truncated = []
    nonblank_repeated = []
    for i, tr in enumerate(trs):
        rep = int(tr.get("{%s}number-rows-repeated" % NS_T) or 1)
        if rep == 1:
            continue
        cells = []
        for tc in tr:
            vt = tc.get("{%s}value-type" % NS_O)
            cells.append((vt, row_text(tc)))
        blank = all(vt is None and txt.strip() == "" for vt, txt in cells)
        if not blank:
            nonblank_repeated.append({"elem": i, "repeat": rep, "cells": cells[:4]})
        if rep > CAP:
            truncated.append({"elem": i, "repeat_original": rep, "repeat_used": CAP,
                              "blank": blank,
                              "first_cell_value_type": cells[0][0] if cells else None,
                              "first_cell_text": (cells[0][1][:40] if cells else "")})
    print("  row elements with repeat>1 and NON-blank content: %d  %s"
          % (len(nonblank_repeated), nonblank_repeated[:3]))
    print("  row elements TRUNCATED (repeat > %d): %d" % (CAP, len(truncated)))
    for t in truncated:
        print("     elem %d: repeat %d -> %d | blank=%s | first cell value-type=%r text=%r"
              % (t["elem"], t["repeat_original"], t["repeat_used"], t["blank"],
                 t["first_cell_value_type"], t["first_cell_text"]))
    used = 0
    for tr in trs:
        rep = int(tr.get("{%s}number-rows-repeated" % NS_T) or 1)
        cells = [(tc.get("{%s}value-type" % NS_O), row_text(tc)) for tc in tr]
        blank = all(vt is None and x.strip() == "" for vt, x in cells)
        if rep > CAP and blank:
            rep = CAP
        used += rep
    print("  expanded rows AFTER cap: %d" % used)
    print("  rows dropped by cap: %d (all blank: %s)"
          % (expanded_before - used, all(t["blank"] for t in truncated)))
    print()
