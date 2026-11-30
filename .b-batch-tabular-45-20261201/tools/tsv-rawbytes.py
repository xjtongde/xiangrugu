r"""Show the exact bytes around 41,376 in the odd row and a normal row.

Everything hinges on whether 41,376 is quoted in the source. If it is quoted, the csv
module reads it as one field and it is a genuine extra column that the authority does not
account for. If it is unquoted, the file is malformed at that point and its intended
column placement is unknowable from the bytes alone.

A byte-level dump of both rows settles it without interpretation.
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


t = [x for x in json.load(open(WORK + "/tsv-targets.json"))
     if x["name"].startswith("v4_time_cnty_pts_txt")][0]
blob = resolve(t["chain"])

# work on raw bytes, not decoded text, so nothing is normalised away
raw = blob
lines_b = raw.split(b"\n")
print("file: %s" % t["name"])
print("total lines: %d" % len(lines_b))
for ln in (1092, 1094, 1096):
    row = lines_b[ln - 1].rstrip(b"\r")
    print("\n--- line %d (len %d bytes) ---" % (ln, len(row)))
    idx = row.find(b"41,376")
    if idx < 0:
        print("  41,376 not present")
        continue
    lo = max(0, idx - 60)
    hi = min(len(row), idx + 40)
    seg = row[lo:hi]
    print("  context bytes : %r" % seg)
    # the decisive question: is the character immediately before the value a quote?
    before = row[max(0, idx - 3):idx]
    after = row[idx + len(b"41,376"):idx + len(b"41,376") + 3]
    print("  3 bytes before   : %r   (quote=%s)" % (before, b'"' in before))
    print("  3 bytes after    : %r   (quote=%s)" % (after, b'"' in after))
    print("  char before value: %r" % chr(row[idx - 1]))
    print("  char after value : %r" % chr(row[idx + 6]))

print("\n--- for contrast, a normal DATA_SRC style value in a well-formed row ---")
row = lines_b[1091].rstrip(b"\r")
i = row.find(b"FROM_FD")
print("  line 1092 context: %r" % row[max(0, i - 30):i + 20])
