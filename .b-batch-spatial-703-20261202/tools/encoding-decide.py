r"""Decide each file's encoding by an exact round trip, not by how Chinese the output looks.

The previous probe scored candidate encodings by what fraction of characters fell in the
CJK block. That is not enough: the same bytes often decode to different but equally
plausible Han characters under gbk and big5, so a file can score well under the wrong
code page. Pairs of files sharing a name and differing only in encoding also made the
scoring look ambiguous.

The test here is exact. An encoding is accepted for a file only if every character-field
sample decodes without error AND re-encoding the result reproduces the original bytes. A
wrong code page almost never round trips, because its byte-to-character table is not the
inverse of the one that produced the bytes. Where two encodings both round trip, that is
reported as genuine ambiguity rather than silently picking one.

The utf-8 case is settled first: a byte string that is valid utf-8 and re-encodes to
itself is utf-8 with near certainty for text that contains non-ASCII, since a gbk or big5
stream of Han characters rarely forms valid multi-byte utf-8.
"""
import io
import json
import os
import sys
import zipfile

sys.path.insert(0, "/work/repo")
from datamgmt.truth import dbf as dbfmod

ROOT = "/mnt/wd61workmetadata/usedata"
OUT = "/work/out"
CANDIDATES = ["utf-8", "gbk", "gb18030", "big5", "cp1252", "latin-1"]


def resolve(chain):
    segs = chain.split("!")
    base = os.path.join(ROOT, segs[0])
    if len(segs) == 1:
        return open(base, "rb").read()

    def lookup(z, relpath):
        names = z.namelist()
        low = relpath.lower().replace("\\", "/")
        for n in names:
            if n == relpath:
                return n
        for n in names:
            if n.replace("\\", "/").lower() == low:
                return n
        for n in names:
            if n.replace("\\", "/").lower().endswith("/" + low):
                return n
        return None

    def walk(z, relpath):
        hit = lookup(z, relpath)
        if hit is not None:
            return z.read(hit)
        parts = relpath.split("/")
        for i in range(len(parts), 0, -1):
            pref = "/".join(parts[:i])
            hit = lookup(z, pref)
            if hit is None:
                continue
            blob = z.read(hit)
            rest = "/".join(parts[i:])
            try:
                inner = zipfile.ZipFile(io.BytesIO(blob))
            except Exception:
                if rest:
                    continue
                return blob
            return walk(inner, rest) if rest else blob
        raise KeyError(relpath)

    return walk(zipfile.ZipFile(io.BytesIO(open(base, "rb").read())), "/".join(segs[1:]))


def sibling(chain, suffix):
    head, _, last = chain.rpartition("/")
    return resolve((head + "/" if head else "") + last.rsplit(".", 1)[0] + suffix)


def has_nonascii(raw):
    return any(b > 0x7F for b in raw)


def probe(obj):
    rec = {"table": obj.get("candidate_table_name"), "driver": None, "cpg": None}
    try:
        chain = obj["primary_member"]
        dbf_bytes = sibling(chain, ".dbf")
    except Exception as exc:
        rec["error"] = "%s: %s" % (type(exc).__name__, exc)
        rec["chosen"] = None
        return rec
    d = dbfmod.parse_dbf(dbf_bytes)
    rec["driver"] = d["language_driver"]
    try:
        rec["cpg"] = sibling(chain, ".cpg").decode("latin-1").strip()
    except Exception:
        rec["cpg"] = None

    samples = []
    for vals, deleted in dbfmod.iter_records(dbf_bytes):
        for f, v in zip(d["fields"], vals):
            if f["type"] == "C":
                body = v.strip()
                if body and has_nonascii(body):
                    samples.append(body)
        if len(samples) >= 60:
            break

    rec["n_nonascii_samples"] = len(samples)
    if not samples:
        rec["chosen"] = "ascii-only"
        rec["passers"] = []
        return rec

    passers = []
    detail = {}
    for enc in CANDIDATES:
        ok = 0
        first_bad = None
        for raw in samples:
            try:
                s = raw.decode(enc)
            except Exception as exc:
                first_bad = "decode: %s" % exc
                continue
            if not any(ord(ch) > 0x7F for ch in s):
                first_bad = "ascii-for-nonascii-bytes"
                continue
            try:
                if s.encode(enc) != raw:
                    first_bad = "reencode-mismatch"
                    continue
            except Exception as exc:
                first_bad = "reencode-error: %s" % exc
                continue
            ok += 1
        detail[enc] = {"roundtrip_ok": ok, "of": len(samples),
                       "all": ok == len(samples), "first_bad": first_bad}
        if ok == len(samples):
            passers.append(enc)

    rec["detail"] = detail
    rec["passers"] = passers
    if len(passers) == 1:
        rec["chosen"] = passers[0]
        rec["ambiguous"] = False
    elif len(passers) > 1:
        # prefer utf-8, then gb18030 (a superset of gbk), then the first in candidate order
        order = {e: i for i, e in enumerate(CANDIDATES)}
        prec = {"utf-8": 0, "gb18030": 1, "gbk": 2, "big5": 3, "cp1252": 4, "latin-1": 5}
        rec["chosen"] = sorted(passers, key=lambda e: prec.get(e, 9))[0]
        rec["ambiguous"] = True
    else:
        rec["chosen"] = None
        rec["ambiguous"] = False
    # the sample that decides, for eyeballing
    try:
        rec["sample"] = samples[0].decode(rec["chosen"]) if rec["chosen"] else None
    except Exception:
        rec["sample"] = None
    return rec


def main():
    mapping = json.load(open("/work/object-mapping.json"))
    objs = [o for o in mapping["proposed_objects"]
            if o["carrier"] in ("shapefile", "shapefile_partial_no_dbf")]
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else 0
    if limit:
        objs = objs[:limit]
    out = []
    for i, o in enumerate(objs, 1):
        r = probe(o)
        out.append(r)
        print("[%3d/%d] %-14s driver=%-4s cpg=%-8s chosen=%-10s passers=%s %s"
              % (i, len(objs), (r["table"] or "")[-14:], r.get("driver"),
                 r.get("cpg") or "-", r.get("chosen"), ",".join(r.get("passers") or []),
                 (r.get("sample") or "")[:20]))
    json.dump(out, open(os.path.join(OUT, "encoding-decide.json"), "w"),
              ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
