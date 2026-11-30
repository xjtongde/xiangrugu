r"""Decide the attribute encoding by decoding real values, not by trusting a header byte.

The DBF language driver byte is a hint: 0x57 means "ANSI code page", which does not say
which one. 678 of the 703 candidates carry 0x57 and 24 carry 0x00, so neither value
identifies an encoding on its own.

So this takes the same candidate files and decodes a sample of their character fields
under several plausible code pages, then reports which one yields text that is actually
Chinese. A wrong code page does not raise; it produces plausible-looking mojibake, which
is why the test is "does this look like Chinese" rather than "did decoding succeed".
"""
import io
import json
import os
import struct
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
        for cand in (relpath, relpath.replace("\\", "/")):
            if cand in names:
                return cand
        low = relpath.lower().replace("\\", "/")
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


def cjk_ratio(s):
    """Fraction of non-space characters that are CJK. Random bytes land near zero."""
    t = [ch for ch in s if not ch.isspace()]
    if not t:
        return 0.0
    cjk = sum(1 for ch in t
              if "\u4e00" <= ch <= "\u9fff" or "\u3400" <= ch <= "\u4dbf")
    return cjk / len(t)


def probe(obj):
    rec = {"table": obj.get("candidate_table_name"),
           "driver": None, "cpg": None, "tests": []}
    try:
        shp_chain = obj["primary_member"]
        dbf_bytes = sibling(shp_chain, ".dbf")
    except Exception as exc:
        rec["error"] = str(exc)
        return rec
    d = dbfmod.parse_dbf(dbf_bytes)
    rec["driver"] = d["language_driver"]
    try:
        rec["cpg"] = sibling(shp_chain, ".cpg").decode("latin-1").strip()
    except Exception:
        rec["cpg"] = None

    # collect a handful of character-field samples
    samples = []
    for vals, deleted in dbfmod.iter_records(dbf_bytes):
        for f, v in zip(d["fields"], vals):
            if f["type"] == "C":
                body = v.strip()
                if body:
                    samples.append(body)
        if len(samples) >= 40:
            break

    best = None
    for enc in CANDIDATES:
        good = 0
        total = 0
        shown = None
        for raw in samples:
            try:
                s = raw.decode(enc)
            except Exception:
                continue
            total += 1
            r = cjk_ratio(s)
            if r > 0:
                good += 1
            if shown is None and r > 0:
                shown = s
        if total:
            score = good / float(total)
            rec["tests"].append({"enc": enc, "decoded": total,
                                 "with_cjk": good, "ratio": round(score, 4),
                                 "sample": shown})
            if best is None or score > best["ratio"]:
                best = {"enc": enc, "ratio": score, "sample": shown}
    rec["best_enc"] = best["enc"] if best else None
    rec["best_ratio"] = best["ratio"] if best else 0.0
    rec["best_sample"] = best["sample"] if best else None
    rec["n_char_samples"] = len(samples)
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
        print("[%3d/%d] %-46s driver=%-4s cpg=%-8s best=%-8s ratio=%-6s %s"
              % (i, len(objs), (r["table"] or "")[-46:], r.get("driver"),
                 r.get("cpg") or "-", r.get("best_enc") or "-",
                 r.get("best_ratio"), (r.get("best_sample") or "")[:24]))
    json.dump(out, open(os.path.join(OUT, "encoding-probe.json"), "w"),
              ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
