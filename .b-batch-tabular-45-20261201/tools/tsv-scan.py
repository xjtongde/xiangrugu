r"""Check the five loadable TSV sources for single-letter N fields before loading.

The workbook load just lost 3,025 values because a field of exactly "N" was taken for
a NULL marker. Even with the marker fixed, these five files have never been read, so
the question "does this data contain bare N fields, and how many" is answered here
first - if they do, the load is also a live test that the fix works on the TSV path.

The files also carry encodings other than UTF-8 (the _gbk_ variants), so decoding is
reported per file rather than assumed. Counting is done on decoded fields, because a
multibyte character could otherwise straddle what looks like a tab.
"""
import hashlib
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


def decode(blob, enc):
    try:
        return blob.decode(enc), enc, None
    except Exception as e:
        return None, enc, "%s: %s" % (type(e).__name__, e)


FILES = json.load(open(WORK + "/tsv-targets.json"))
report = []
for t in FILES:
    name = t["name"]
    rec = {"name": name, "declared_encoding": t["encoding"]}
    try:
        blob = resolve(t["chain"])
        rec["bytes"] = len(blob)
        rec["sha256"] = hashlib.sha256(blob).hexdigest()
        text, enc, err = decode(blob, t["encoding"])
        print("  declared encoding %-10r delimiter %r" % (t["encoding"], t["delimiter"]))
        if text is None:
            rec["ok"] = False
            rec["error"] = "decode with %s failed: %s" % (t["encoding"], err)
            report.append(rec)
            print("  %-56s DECODE FAIL (%s)" % (name, t["encoding"]))
            continue
        rec["decoded_with"] = enc
        lines = text.split("\n")
        if lines and lines[-1] == "":
            lines.pop()
        n_bare_N = 0
        n_empty = 0
        n_fields = 0
        cols_seen = set()
        for ln in lines:
            ln = ln.rstrip("\r")
            # The authority records the delimiter per file; these five are comma
            # delimited despite the .txt/.tsv naming, so splitting on tab would
            # collapse every row into one field and report a false column count.
            fields = ln.split(t["delimiter"] or "\t")
            cols_seen.add(len(fields))
            for f in fields:
                n_fields += 1
                if f == "N":
                    n_bare_N += 1
                elif f == "":
                    n_empty += 1
        rec.update({"data_rows": len(lines), "fields": n_fields,
                    "bare_N": n_bare_N, "empty": n_empty,
                    "column_widths": sorted(cols_seen), "ok": True})
        report.append(rec)
        print("  %-56s rows=%-6d cols=%-2s fields=%-7d bareN=%-6d empty=%-6d"
              % (name, len(lines), ",".join(map(str, sorted(cols_seen)))[:12],
                 n_fields, n_bare_N, n_empty))
    except Exception as e:
        rec["ok"] = False
        rec["error"] = "%s: %s" % (type(e).__name__, e)
        report.append(rec)
        print("  %-56s FAIL %s" % (name, rec["error"]))

print()
print("--- files containing bare N fields (fixed marker will load them as 'N') ---")
hits = [r for r in report if r.get("bare_N")]
if hits:
    for r in hits:
        print("  %-56s %d" % (r["name"], r["bare_N"]))
else:
    print("  (none)")
print()
print("--- files whose declared encoding failed to decode ---")
bad = [r for r in report if not r.get("ok")]
print("  %d" % len(bad))
for r in bad:
    print("    %s: %s" % (r["name"], r.get("error")))
json.dump(report, open(WORK + "/out/tsv-scan.json", "w"), ensure_ascii=False, indent=1)
