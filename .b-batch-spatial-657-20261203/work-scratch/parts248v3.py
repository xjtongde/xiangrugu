#!/usr/bin/env python3
"""Reconcile the 248-part record in both directions with two independent parsers.

The question is not whether 248 looks plausible but whether the source NumParts field says 248
and the database says 248. A parser that split one record into many would produce a matching
count on one side only, so both sides are computed from different inputs: shp bytes and the
loaded geometry.
"""
import io
import json
import os
import struct
import subprocess
import zipfile

ROOT = "/mnt/wd61workmetadata/usedata"
SC = "r72b"
WL = {o["table"][-8:]: o for o in json.load(open("/tmp/release-72-whitelist.json"))["objects"]}
TARGETS = ["cd442878", "8dffe524", "f12e736a", "90da5369"]


def resolve(chain):
    """Walk nested archives by locating the longest matching directory prefix at each level."""
    segs = chain.split("!")
    base = os.path.join(ROOT, segs[0])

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


def psql(sql):
    p = subprocess.run(["docker", "exec", "-i", "xrg-iso-spatial-pg", "psql", "-U", "postgres",
                        "-d", "xiangrugu", "-X", "-q", "-t", "-A", "-v", "ON_ERROR_STOP=1"],
                       input=sql.encode(), capture_output=True)
    if p.returncode != 0:
        raise RuntimeError(p.stderr.decode()[:300])
    return p.stdout.decode()


print("%-10s %-8s %-8s %-8s %-10s %-10s %-6s" %
      ("对象", "sg_row", "源NumParts", "库NumGeom", "源NumPoints", "库NPoints", "逐部件"))
for suf in TARGETS:
    o = WL[suf]
    chain = o["primary_member"]
    if not chain.lower().endswith(".shp"):
        chain = chain.rsplit(".", 1)[0] + ".shp"
    shp = resolve(chain)
    pos, idx = 100, 0
    while pos + 8 <= len(shp):
        clen = struct.unpack(">i", shp[pos + 4:pos + 8])[0] * 2
        body = shp[pos + 8:pos + 8 + clen]
        pos += 8 + clen
        idx += 1
        st = struct.unpack("<i", body[0:4])[0]
        if st not in (3, 13, 23):
            continue
        # NumParts and NumPoints are read straight from the record body, independent of any
        # assumption made while splitting the point stream
        nparts, npts = struct.unpack("<2i", body[36:44])
        if nparts < 2:
            continue
        parts = struct.unpack("<%di" % nparts, body[44:44 + 4 * nparts])
        src_counts = [(parts[i + 1] if i + 1 < nparts else npts) - parts[i]
                      for i in range(nparts)]
        tbl = "%s.\"%s\"" % (SC, o["table"])
        db = psql("SELECT ST_NumGeometries(sg_geom)::text || '|' || "
                  "ST_NPoints(sg_geom)::text FROM %s WHERE sg_row=%d;" % (tbl, idx)).strip().split("|")
        per = psql("SELECT ST_NPoints(ST_GeometryN(sg_geom, i)) FROM %s, "
                   "generate_series(1, ST_NumGeometries(sg_geom)) i "
                   "WHERE sg_row=%d ORDER BY i;" % (tbl, idx))
        db_counts = [int(x) for x in per.split() if x.strip()]
        print("%-10s %-8d %-8d %-8s %-10d %-10s %-6s" %
              (suf, idx, nparts, db[0], npts, db[1],
               "一致" if db_counts == src_counts else "不一致"))
