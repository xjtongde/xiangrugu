#!/usr/bin/env python3
"""Count null-shape records in each of the 72 sources straight from the shp bytes.

The expected null count has to come from the source, not from the contract and not from a
guess: a record whose shape type is 0 has no geometry at all, so the loader must write NULL
for it. Without this baseline a readback cannot tell a correctly-nulled record from a lost one.
"""
import io
import json
import os
import struct
import zipfile

ROOT = "/mnt/wd61workmetadata/usedata"
WL = json.load(open(os.environ.get("WL", "/tmp/release-72-whitelist.json")))["objects"]
OUT = os.environ.get("OUT", "/tmp/release-72-empty-baseline.json")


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


def scan(shp):
    """Return (declared_type, total_records, null_records, part_histogram)."""
    stype = struct.unpack("<i", shp[32:36])[0]
    pos, n, nulls = 100, 0, 0
    hist = {}
    while pos + 8 <= len(shp):
        clen = struct.unpack(">i", shp[pos + 4:pos + 8])[0] * 2
        body = shp[pos + 8:pos + 8 + clen]
        pos += 8 + clen
        n += 1
        st = struct.unpack("<i", body[0:4])[0]
        if st == 0:
            nulls += 1
            continue
        if st in (3, 13, 23):
            nparts = struct.unpack("<i", body[36:40])[0]
            hist[nparts] = hist.get(nparts, 0) + 1
        elif st in (1, 11, 21, 8, 18, 28):
            hist[1] = hist.get(1, 0) + 1
        elif st in (5, 15, 25):
            hist["polygon"] = hist.get("polygon", 0) + 1
        else:
            hist["type_%d" % st] = hist.get("type_%d" % st, 0) + 1
    return stype, n, nulls, hist


rows = []
for o in WL:
    suf = o["table"][-8:]
    row = {"table": o["table"], "suffix": suf, "contract_records": o["records"],
           "encoding": o["encoding"], "geom_type": o["target_geom_type"]}
    try:
        m = o["primary_member"]
        if m.lower().endswith(".shp"):
            chain = m
        else:
            chain = m.rsplit(".", 1)[0] + ".shp"
        stype, n, nulls, hist = scan(resolve(chain))
        row.update({"shape_type": stype, "shp_records": n, "null_shapes": nulls,
                    "part_hist": {str(k): v for k, v in sorted(hist.items(), key=lambda x: str(x[0]))},
                    "status": "ok"})
        if n != o["records"]:
            row["status"] = "RECORD_MISMATCH"
    except Exception as e:
        row.update({"status": "ERROR", "error": "%s: %s" % (type(e).__name__, str(e)[:120])})
    rows.append(row)

json.dump(rows, open(OUT, "w"),
          ensure_ascii=False, indent=1)

bad = [r for r in rows if r["status"] != "ok"]
tot_rec = sum(r["contract_records"] for r in rows)
tot_null = sum(r.get("null_shapes", 0) for r in rows)
print("对象 %d  合同记录合计 %d  源字节空几何合计 %d" % (len(rows), tot_rec, tot_null))
print("状态分布:", {s: sum(1 for r in rows if r["status"] == s) for s in set(r["status"] for r in rows)})
if bad:
    print("\n异常对象:")
    for r in bad:
        print("  %s rec=%s status=%s %s" % (r["suffix"], r["contract_records"], r["status"],
                                            r.get("error", "")))
print("\n空几何 >0 的对象:")
for r in rows:
    if r.get("null_shapes"):
        print("  %s rec=%-5d null=%d type=%d" % (r["suffix"], r["contract_records"],
                                                 r["null_shapes"], r.get("shape_type", -1)))
print("\nshape_type 分布:", {t: sum(1 for r in rows if r.get("shape_type") == t)
                            for t in set(r.get("shape_type") for r in rows)})
