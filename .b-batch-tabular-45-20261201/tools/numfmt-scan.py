r"""Does rendering XLS cells to text preserve the numbers the source actually holds?

Three representations are compared per numeric cell: the float xlrd returns, the text
the payload carries, and what that text becomes when parsed back. A round-trip that is
not exact means the load changed a value, and row counts would never show it.

The specific worries:

  * Integers rendered with a trailing .0. "123.0" where the sheet holds 123 is format
    pollution that later comparisons (and any numeric cast) will trip on.
  * More than 15 significant digits. Excel itself only carries 15; repr(float) can
    emit 17. If the extra digits are binary noise rather than source data, keeping them
    invents precision that was never there.
  * Long digit strings that a float cannot represent exactly at all - identifiers and
    codes that must not be routed through float.

So the scan separates numeric cells by whether the text round-trips, and reports the
offenders with their sheet, cell and both forms.
"""
import hashlib
import io
import json
import os
import re
import sys
import zipfile

import xlrd

SNAP = "/snap/2026-10-07-bootstrap"
WORK = "/work"
INT_RE = re.compile(r"^-?\d+$")
FLOAT_RE = re.compile(r"^-?\d+\.\d+$")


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


def cell_text(sh, r, c, datemode):
    """Must match build-workbooks.py exactly or the scan describes a different loader."""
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


def sigdigits(s):
    d = s.lstrip("-").replace(".", "").lstrip("0") or "0"
    return len(d)


def main():
    targets = json.load(open(WORK + "/numfmt-targets.json"))
    grand = {"numeric_cells": 0, "int_rendered_with_dot0": 0,
             "sig_gt_15": 0, "roundtrip_fail": 0, "longest_digit_string": ("", 0, ""),
             "float_text_cells": 0, "integral_float_cells": 0}
    rows = []
    offenders = []
    for t in targets:
        name = t["name"]
        try:
            blob = resolve(t["chain"])
            wb = xlrd.open_workbook(file_contents=blob, on_demand=True)
            sh = wb.sheet_by_name(t["sheet"])
            ncols = min(sh.ncols, t["ncols"])
            stat = {"name": name, "sheet": t["sheet"],
                    "numeric": 0, "dot0": 0, "sig15": 0, "rt_fail": 0,
                    "float_text": 0, "integral": 0, "longest": ("", 0)}
            for r in range(1, sh.nrows):
                for c in range(ncols):
                    ct = sh.cell_type(r, c)
                    raw = sh.cell_value(r, c)
                    if ct != xlrd.XL_CELL_NUMBER:
                        continue
                    stat["numeric"] += 1
                    txt = cell_text(sh, r, c, wb.datemode)
                    if isinstance(raw, float) and raw.is_integer():
                        stat["integral"] += 1
                        if "." in txt:
                            stat["dot0"] += 1
                            offenders.append((name, r + 1, c + 1, "INT_WITH_DOT0", raw, txt))
                    if FLOAT_RE.match(txt):
                        stat["float_text"] += 1
                    sd = sigdigits(txt)
                    if sd > 15:
                        stat["sig15"] += 1
                        offenders.append((name, r + 1, c + 1, "SIG_GT_15", raw, txt))
                    # exact round-trip: the text, parsed as float, must equal the source
                    try:
                        if float(txt) != raw:
                            stat["rt_fail"] += 1
                            offenders.append((name, r + 1, c + 1, "ROUNDTRIP", raw, txt))
                    except Exception:
                        stat["rt_fail"] += 1
                        offenders.append((name, r + 1, c + 1, "UNPARSEABLE", raw, txt))
                    digits = sum(ch.isdigit() for ch in txt)
                    if digits > stat["longest"][1]:
                        stat["longest"] = (txt, digits)
            rows.append(stat)
            grand["numeric_cells"] += stat["numeric"]
            grand["int_rendered_with_dot0"] += stat["dot0"]
            grand["sig_gt_15"] += stat["sig15"]
            grand["roundtrip_fail"] += stat["rt_fail"]
            grand["float_text_cells"] += stat["float_text"]
            grand["integral_float_cells"] += stat["integral"]
            if stat["longest"][1] > grand["longest_digit_string"][1]:
                grand["longest_digit_string"] = (name, stat["longest"][1], stat["longest"][0])
        except Exception as e:
            rows.append({"name": name, "error": "%s: %s" % (type(e).__name__, e)})

    print("%-58s %8s %6s %6s %6s %6s %s"
          % ("table", "numeric", ".0int", "sig>15", "rtfail", "float", "longest"))
    for s in rows:
        if "error" in s:
            print("  %-58s ERROR %s" % (s["name"], s["error"]))
            continue
        print("  %-58s %8d %6d %6d %6d %6d %s(%d)"
              % (s["name"], s["numeric"], s["dot0"], s["sig15"], s["rt_fail"],
                 s["float_text"], s["longest"][0][:22], s["longest"][1]))
    print()
    print("--- totals over %d xls ---" % len(rows))
    print("  numeric cells                  : %d" % grand["numeric_cells"])
    print("  integral floats                : %d" % grand["integral_float_cells"])
    print("  integers rendered with .0      : %d" % grand["int_rendered_with_dot0"])
    print("  >15 significant digits         : %d" % grand["sig_gt_15"])
    print("  round-trip failures            : %d" % grand["roundtrip_fail"])
    print("  cells with float text (a.b)    : %d" % grand["float_text_cells"])
    print("  longest digit string           : %s  (%d digits) in %s"
          % (grand["longest_digit_string"][2], grand["longest_digit_string"][1],
             grand["longest_digit_string"][0]))
    print("\n--- offenders (first 25) ---")
    for o in offenders[:25]:
        print("  %-52s r%-5d c%-4d %-14s raw=%-22r text=%r" % o)
    print("  total offenders: %d" % len(offenders))
    json.dump({"tables": rows, "totals": grand,
               "offenders": offenders[:500]},
              open(WORK + "/out/numfmt-scan.json", "w"), ensure_ascii=False, indent=1)
    return 0


raise SystemExit(main())
