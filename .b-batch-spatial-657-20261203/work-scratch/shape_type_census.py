#!/usr/bin/env python3
"""Count shape types per record across the 133 sources, looking for M-bearing types.

The contract declares only Point / MultiPoint / PointZ / MultiLineString. If a source record
carries a type code that includes a measure (21/23/28), the measure exists in the file and the
contract does not describe it, so it has to be found and reported rather than dropped.
"""
import io
import json
import os
import struct
import sys
import zipfile

ROOT = "/mnt/wd61workmetadata/usedata"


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


NAMES = {0: "Null", 1: "Point", 3: "PolyLine", 5: "Polygon", 8: "MultiPoint",
         11: "PointZ", 13: "PolyLineZ", 15: "PolygonZ", 18: "MultiPointZ",
         21: "PointM", 23: "PolyLineM", 25: "PolygonM", 28: "MultiPointM",
         31: "MultiPatch"}
M_TYPES = {21, 23, 25, 28}

data = json.load(open(sys.argv[1]))
objs = data["objects"] if isinstance(data, dict) else data
out = []
m_found = []
for o in objs:
    suf = o["table"][-8:]
    chain = o["primary_member"]
    if not chain.lower().endswith(".shp"):
        chain = chain.rsplit(".", 1)[0] + ".shp"
    try:
        raw = resolve(chain)
    except Exception as e:
        out.append({"suffix": suf, "error": "%s: %s" % (type(e).__name__, str(e)[:120])})
        continue
    hdr = struct.unpack("<i", raw[32:36])[0]
    pos, types = 100, {}
    while pos + 8 <= len(raw):
        clen = struct.unpack(">i", raw[pos + 4:pos + 8])[0] * 2
        body = raw[pos + 8:pos + 8 + clen]
        pos += 8 + clen
        st = struct.unpack("<i", body[0:4])[0] if len(body) >= 4 else -1
        types[st] = types.get(st, 0) + 1
    rec = {"suffix": suf, "header_type": hdr, "record_types": types,
           "contract_type": o["target_geom_type"], "contract_source_esri": o.get("source_geom_type_esri"),
           "records": o["records"], "sum_types": sum(types.values()),
           "has_m": any(k in M_TYPES for k in types)}
    out.append(rec)
    if rec["has_m"]:
        m_found.append(rec)

json.dump(out, open("/tmp/shape-census.json", "w"), ensure_ascii=False, indent=1)

print("普查 %d 个对象" % len(out))
print("有错误的对象: %d" % sum(1 for r in out if "error" in r))
print("记录数与合同不符: %d" % sum(1 for r in out if "sum_types" in r and r["sum_types"] != r["records"]))
print()
import collections
alltypes = collections.Counter()
for r in out:
    for k, v in r.get("record_types", {}).items():
        alltypes[k] += v
print("全部 shape_type 分布（记录数）:")
for k in sorted(alltypes):
    print("  %-3d %-12s %d  %s" % (k, NAMES.get(k, "?"), alltypes[k],
                                   "<-- 带 M" if k in M_TYPES else ""))
print()
print("★ 含 M 维类型的对象: %d 个" % len(m_found))
for r in m_found:
    print("  %s rec=%d types=%s" % (r["suffix"], r["records"], r["record_types"]))
print()
hdr_types = collections.Counter(r.get("header_type") for r in out if "header_type" in r)
print("文件头 shape_type 分布:", dict(hdr_types))
