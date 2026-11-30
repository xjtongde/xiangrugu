#!/usr/bin/env python3
"""Resolve every workbook source chain to bytes and hash it.

The point of this box is mirror detection, and the rule is that suspected mirrors
merge only with equality evidence. Row/column/sheet-name agreement is not evidence:
two snapshots of the same table at different versions share all three. So this
script does one thing - resolve the chain and report the sha256 of the actual bytes,
plus the size - and nothing else.

Chains look like
  harvard-full/doi_10_7910/DVN/PDGOZ0/V4_Data_Archive.zip!shapefiles/X.zip/Y.xls
which means: open the outer zip, then descend through nested zips until the trailing
member is reached. An earlier box established that the way to walk it is to take the
longest entry prefix that opens as a zip and continue from there; a plain
namelist() lookup fails on these because the depth varies.

Identical chains are also reported, since two names pointing at one path is not a
mirror pair to be merged - it is one file that would be loaded twice.
"""
import collections
import hashlib
import io
import json
import os
import sys
import zipfile

SNAP = "/snap/2026-10-07-bootstrap"
TARGETS = "/work/targets-45.json"


def resolve(chain):
    segs = chain.split("!")
    blob = open(os.path.join(SNAP, segs[0]), "rb").read()
    if len(segs) == 1:
        return blob
    target = "/".join(segs[1:])

    def find(zf, path):
        if path in zf.namelist():
            return zf.read(path)
        parts = path.split("/")
        for i in range(len(parts), 0, -1):
            pre = "/".join(parts[:i])
            if pre in zf.namelist():
                data = zf.read(pre)
                rest = "/".join(parts[i:])
                try:
                    inner = zipfile.ZipFile(io.BytesIO(data))
                except zipfile.BadZipFile:
                    if rest:
                        continue
                    return data
                return find(inner, rest) if rest else data
        raise KeyError("member not found: %r" % path)

    return find(zipfile.ZipFile(io.BytesIO(blob)), target)


def main():
    t = json.load(open(TARGETS))
    rows = []
    for r in t["workbooks"] + t["texts"]:
        rec = {"name": r["name"], "carrier": r["carrier"], "chain": r["chain"]}
        try:
            blob = resolve(r["chain"])
            rec["bytes"] = len(blob)
            rec["sha256"] = hashlib.sha256(blob).hexdigest()
            rec["ok"] = True
        except Exception as e:
            rec["ok"] = False
            rec["error"] = "%s: %s" % (type(e).__name__, e)
        rows.append(rec)

    ok = [r for r in rows if r["ok"]]
    bad = [r for r in rows if not r["ok"]]
    print("RESOLVED=%d  FAILED=%d  (of %d)" % (len(ok), len(bad), len(rows)))
    for r in bad:
        print("  FAIL %-58s %s" % (r["name"], r["error"]))

    # identical chains: one file under two names
    bychain = collections.defaultdict(list)
    for r in ok:
        bychain[r["chain"]].append(r["name"])
    dupchain = {k: v for k, v in bychain.items() if len(v) > 1}
    print("\nIDENTICAL_CHAINS=%d" % len(dupchain))
    for k, v in dupchain.items():
        print("  chain: %s" % k)
        for n in v:
            print("     - %s" % n)

    # identical byte content under different chains
    bysha = collections.defaultdict(list)
    for r in ok:
        bysha[r["sha256"]].append(r)
    dupbytes = {k: v for k, v in bysha.items() if len(v) > 1}
    print("\nIDENTICAL_BYTES_GROUPS=%d" % len(dupbytes))
    for sha, v in dupbytes.items():
        distinct = {r["chain"] for r in v}
        print("  sha=%s  n=%d  distinct_chains=%d" % (sha, len(v), len(distinct)))
        for r in v:
            print("     %-6s %-58s %d B" % (r["carrier"], r["name"], r["bytes"]))

    json.dump({"objects": rows,
               "identical_chains": dupchain,
               "identical_bytes_groups": {k: [r["name"] for r in v]
                                          for k, v in dupbytes.items()}},
              open("/work/source-shas.json", "w"), ensure_ascii=False, indent=1)
    print("\nwrote /work/source-shas.json")
    return 0 if not bad else 4


if __name__ == "__main__":
    sys.exit(main())