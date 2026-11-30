r"""Print what the STRONG calls actually decode to, so the decoding can be judged by eye.

A clean_rate gap above 0.10 was the acceptance test, and that is a statistical property of
the whole field, not proof about any one string: a wrong code page can still land most of
its output inside the Han block while producing names that no atlas contains.

So this prints raw samples for a fixed, reproducible sample per encoding, with the bytes
shown alongside, letting a reader confirm the characters are real place names rather than
plausible-looking Han. Sampling is deterministic (sorted by table, take the first N) so the
same ten come back every run and can be checked independently.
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


def samples_for(obj, enc, want=5):
    chain = obj["primary_member"]
    dbf_bytes = sibling(chain, ".dbf")
    d = dbfmod.parse_dbf(dbf_bytes)
    got = []
    seen = set()
    for vals, deleted in dbfmod.iter_records(dbf_bytes):
        for f, v in zip(d["fields"], vals):
            if f["type"] != "C":
                continue
            body = v.strip()
            if not body or not any(b > 0x7F for b in body):
                continue
            try:
                s = body.decode(enc)
            except Exception:
                continue
            if s in seen:
                continue
            seen.add(s)
            got.append((f["name"], s))
            if len(got) >= want:
                return got
    return got


def main():
    mapping = json.load(open("/work/object-mapping.json"))
    mp = {o["candidate_table_name"]: o for o in mapping["proposed_objects"]
          if o["carrier"] in ("shapefile", "shapefile_partial_no_dbf")}
    encs = json.load(open("/work/out/encoding-final.json"))
    by_enc = {}
    for r in encs:
        if r.get("confidence") == "STRONG":
            by_enc.setdefault(r["chosen"], []).append(r)

    report = {}
    for enc in sorted(by_enc):
        group = sorted(by_enc[enc], key=lambda r: r["table"])
        print("=" * 78)
        print("encoding=%s   STRONG objects=%d   showing first %d (sorted by table)"
              % (enc, len(group), min(10, len(group))))
        print()
        picked = group[:10]
        for r in picked:
            t = r["table"]
            o = mp.get(t)
            if not o:
                continue
            try:
                got = samples_for(o, enc)
            except Exception as exc:
                print("  %s  ERROR %s" % (t[-12:], exc))
                continue
            print("  %-14s driver=%-4s cpg=%-7s" % (t[-12:], r.get("driver"),
                                                    r.get("cpg") or "-"))
            for fname, s in got:
                print("      %-18s %s" % (fname[:18], s))
            report.setdefault(enc, []).append(
                {"table": t, "fields": [{"field": f, "text": s} for f, s in got]})
            print()
        print()

    json.dump(report, open(os.path.join(OUT, "strong-sample.json"), "w"),
              ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
