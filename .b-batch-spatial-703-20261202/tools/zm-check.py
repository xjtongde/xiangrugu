r"""Settle what the two Z-bearing files actually are, from their record bodies.

The mapping for one of them says source_shape_type 13 (PolyLineZ) and, in the same object,
geometry_type_observed "PolygonZM" with target_type_proposal geometry(PolygonZM). Those
cannot both describe one file: 13 is a polyline with Z, 25 is a polygon with Z and M.

The SHAPE TYPE in the main header says what every record should be, but the authoritative
answer is in the record bodies, so this walks them and reports the per-record type, whether
the body is long enough for the points it declares, and whether a Z (and an M) array is
actually present. For a polyline the body carries parts; for a polygon it carries rings -
the same layout, so the distinction is the type code, not the structure.
"""
import io
import json
import os
import struct
import sys
import zipfile

ROOT = "/mnt/wd61workmetadata/usedata"
SHAPE_TYPES = {0: "Null", 1: "Point", 3: "PolyLine", 5: "Polygon", 8: "MultiPoint",
               11: "PointZ", 13: "PolyLineZ", 15: "PolygonZ", 18: "MultiPointZ",
               21: "PointM", 23: "PolyLineM", 25: "PolygonM", 28: "MultiPointM",
               31: "MultiPatch"}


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


CH = "/work/object-mapping.json"
mapping = json.load(open(CH))
targets = [o for o in mapping["proposed_objects"]
           if (o.get("candidate_table_name") or "").endswith(("bad62dd5", "b2e4c045"))]

report = {}
for o in targets:
    name = o["candidate_table_name"]
    gp = o["geometry_proposal"]
    b = resolve(o["primary_member"])
    ftype = struct.unpack_from("<I", b, 32)[0]
    print("=" * 78)
    print("table            :", name)
    print("primary_member   :", o["primary_member"])
    print("header shape_type:", ftype, SHAPE_TYPES.get(ftype))
    print("mapping says     : source_shape_type=%s geometry_type_observed=%s proposal=%s"
          % (gp["source_shape_type"], gp["geometry_type_observed"],
             gp["target_type_proposal"]))

    rec_types = {}
    n = 0
    body_detail = []
    off = 100
    while off + 8 <= len(b):
        clen = struct.unpack_from(">I", b, off + 4)[0]
        cb = off + 8
        rt = struct.unpack_from("<I", b, cb)[0]
        rec_types[rt] = rec_types.get(rt, 0) + 1
        if n < 3:
            d = {"record": n + 1, "type": rt, "content_words": clen,
                 "content_bytes": clen * 2}
            if rt in (3, 5, 13, 15, 23, 25):
                np_, npt = struct.unpack_from("<2I", b, cb + 36)
                d["num_parts"] = np_
                d["num_points"] = npt
                xy_end = cb + 44 + np_ * 4 + npt * 16
                d["xy_end_offset"] = xy_end
                remaining = cb + clen * 2 - xy_end
                d["bytes_after_xy"] = remaining
                # after XY: for Z types a 16-byte range then npt doubles = 16+8*npt
                need_z = 16 + 8 * npt
                d["z_array_expected_bytes"] = need_z
                d["z_range_minmax"] = None
                if remaining >= need_z:
                    zmin, zmax = struct.unpack_from("<2d", b, xy_end)
                    d["z_range_minmax"] = [zmin, zmax]
                    d["has_z"] = True
                else:
                    d["has_z"] = False
                # M array, if present, is another 16+8*npt
                if remaining >= need_z + 16 + 8 * npt:
                    mmin, mmax = struct.unpack_from("<2d", b, xy_end + need_z)
                    d["has_m"] = True
                    d["m_range_minmax"] = [mmin, mmax]
                else:
                    d["has_m"] = False
            body_detail.append(d)
        n += 1
        off += 8 + clen * 2
    print("records          :", n)
    print("record type codes:", {SHAPE_TYPES.get(k, k): v for k, v in rec_types.items()})
    print("first records    :")
    for d in body_detail:
        print("   ", json.dumps(d, ensure_ascii=False))
    report[name] = {"header_shape_type": ftype,
                    "header_shape_type_name": SHAPE_TYPES.get(ftype),
                    "records": n,
                    "record_type_codes": rec_types,
                    "first_records": body_detail}
    print()

json.dump(report, open("/work/out/zm-check.json", "w"), ensure_ascii=False, indent=1)
