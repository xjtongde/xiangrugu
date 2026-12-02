#!/usr/bin/env python3
"""Per-value check of the two freshly loaded tables against source bytes.

The baseline is the source archive, not the payload that was just written: reading the shp and
dbf again is the only way to tell a faithful copy from a faithful copy of a mistake. Geometry
is compared as binary doubles via ST_X/ST_Y/ST_Z, never as WKT text, so formatting cannot hide
a changed coordinate.
"""
import io
import json
import os
import struct
import subprocess
import sys
import zipfile

ROOT = "/mnt/wd61workmetadata/usedata"
CHAIN = {
    "885c243c": "harvard-full/doi_10_7910/DVN/HIMIVE/V3_Data_Archive.zip!shapefiles/v2_time_reg_pts_gb.ZIP/v2_time_reg_pts_gb.shp",
    "bad62dd5": "harvard-full/doi_10_7910/DVN/JIISNB/China_HSR_2016_lines.zip!China_HSR_2016_lines.shp",
}
TBL = {
    "885c243c": "harvard_u2d_full_u2f_doi_u5f_10_u5f_7910_u2f_dvn_u2f___885c243c",
    "bad62dd5": "harvard_u2d_full_u2f_doi_u5f_10_u5f_7910_u2f_dvn_u2f___bad62dd5",
}
ENC = {"885c243c": "gb18030", "bad62dd5": "utf-8"}


def resolve(chain):
    """Open a member that may sit inside several nested zips, returned as bytes."""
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
    """Locate the companion member (.dbf/.prj) next to the .shp inside the same archive."""
    return chain[:chain.rfind(".")] + suffix


def dbf_rows(raw, enc):
    """Decode every record of a dBASE III file into dicts, blanks becoming None."""
    nrec = struct.unpack("<I", raw[4:8])[0]
    hlen = struct.unpack("<H", raw[8:10])[0]
    rlen = struct.unpack("<H", raw[10:12])[0]
    fields = []
    off = 32
    while raw[off] != 0x0D:
        name = raw[off:off + 11].split(b"\x00")[0].decode("ascii")
        ftype = chr(raw[off + 11])
        flen = raw[off + 16]
        fields.append((name, ftype, flen))
        off += 32
    out = []
    pos = hlen
    for _ in range(nrec):
        rec = raw[pos:pos + rlen]
        pos += rlen
        row, cur = {}, 1
        for name, ftype, flen in fields:
            cell = rec[cur:cur + flen]
            cur += flen
            txt = cell.decode(enc).strip()   # strict: a bad byte raises instead of substituting
            row[name.lower()] = txt if txt else None
        out.append(row)
    return out


def shp_parts(raw):
    """Read parts and their points straight from the shp body, no text intermediate."""
    stype = struct.unpack("<i", raw[32:36])[0]
    out = []
    pos = 100
    # records are variable length, so walk while a full 8-byte header remains
    while pos + 8 <= len(raw):
        clen = struct.unpack(">i", raw[pos + 4:pos + 8])[0] * 2
        body = raw[pos + 8:pos + 8 + clen]
        pos += 8 + clen
        st = struct.unpack("<i", body[0:4])[0]
        if st == 0:
            out.append(None)
            continue
        if st in (1, 11, 21):     # point
            x, y = struct.unpack("<2d", body[4:20])
            z = struct.unpack("<d", body[20:28])[0] if st in (11, 21) else None
            out.append([[(x, y, z)]])
        elif st in (3, 13, 23):   # polyline
            nparts, npts = struct.unpack("<2i", body[36:44])
            parts = struct.unpack("<%di" % nparts, body[44:44 + 4 * nparts])
            base = 44 + 4 * nparts
            pts = [struct.unpack("<2d", body[base + 16 * i:base + 16 * i + 16])
                   for i in range(npts)]
            zs = None
            if st in (13, 23):
                zbase = base + 16 * npts + 16
                zs = [struct.unpack("<d", body[zbase + 8 * i:zbase + 8 * i + 8])[0]
                      for i in range(npts)]
            res = []
            for pi in range(nparts):
                s = parts[pi]
                e = parts[pi + 1] if pi + 1 < nparts else npts
                res.append([(pts[i][0], pts[i][1],
                             zs[i] if zs else None) for i in range(s, e)])
            out.append(res)
        else:
            out.append("UNSUPPORTED_TYPE_%d" % st)
    return stype, out


def q(sql):
    p = subprocess.run(["docker", "exec", "-i", "xrg-iso-spatial-pg", "psql", "-U", "postgres",
                        "-d", "xiangrugu", "-X", "-q", "-t", "-A", "-F", "\x1f",
                        "-v", "ON_ERROR_STOP=1"],
                       input=sql.encode(), capture_output=True)
    if p.returncode != 0:
        raise SystemExit("psql failed: %s" % p.stderr.decode()[:500])
    return p.stdout.decode()


def check(suf):
    print("=" * 70)
    print("对象 %s  (%s)" % (suf, TBL[suf][-12:]))
    chain = CHAIN[suf]
    shp = resolve(chain)
    dbf = resolve(chain.replace(".shp", ".dbf"))
    enc = ENC[suf]
    print("  源 shp %d 字节  dbf %d 字节  encoding=%s" % (len(shp), len(dbf), enc))

    srows = dbf_rows(dbf, enc)
    stype, sparts = shp_parts(shp)
    print("  源记录 %d  shp 记录 %d  shape type=%d" % (len(srows), len(sparts), stype))

    tbl = "r72.\"%s\"" % TBL[suf]
    diffs = []

    # ---- attributes: every field of every record, no sampling ----
    cols = [l.split("\x1f") for l in
            q("SELECT string_agg(attname, E'\\x1f' ORDER BY attnum) FROM pg_attribute "
              "WHERE attrelid='%s'::regclass AND attnum>0 AND NOT attisdropped "
              "AND attname NOT IN ('sg_row','sg_wkt','sg_geom');" % tbl).splitlines() if l.strip()]
    cols = cols[0] if cols else []
    dblob = q("SELECT %s FROM %s ORDER BY sg_row;" % (", ".join(cols), tbl))
    drows = [r.split("\x1f") for r in dblob.splitlines() if r.rstrip("\n") or True]
    drows = [r for r in drows if len(r) == len(cols)]

    for i, (s, d) in enumerate(zip(srows, drows), 1):
        for ci, cname in enumerate(cols):
            src = s.get(cname.lower())
            db = d[ci] if d[ci] != "" else None
            if src is None and (db is None or db == ""):
                continue
            if src is not None and db is not None:
                try:                       # numeric equality, not textual
                    if float(src) == float(db):
                        continue
                except ValueError:
                    pass
                if src == db:
                    continue
            diffs.append({"kind": "value", "rec": i, "field": cname,
                          "src": src, "db": db})
    print("  属性: %d 记录 × %d 字段 = %d 个值，差异 %d"
          % (len(srows), len(cols), len(srows) * len(cols),
             sum(1 for x in diffs if x["kind"] == "value")))

    # ---- geometry: binary doubles, part structure, dimensions ----
    g = q("""SELECT sg_row,
             coalesce(ST_NDims(sg_geom)::text,'-'), coalesce(ST_Zmflag(sg_geom)::text,'-'),
             coalesce(ST_NumGeometries(sg_geom)::text,'-'),
             coalesce(ST_NPoints(sg_geom)::text,'-')
             FROM %s ORDER BY sg_row;""" % tbl)
    grows = [l.split("\x1f") for l in g.splitlines() if l.count("\x1f") == 4]
    coords = q("""SELECT sg_row, part, ord,
             ST_X(CASE WHEN is_bare THEN partgeom ELSE ST_PointN(partgeom, ord) END),
             ST_Y(CASE WHEN is_bare THEN partgeom ELSE ST_PointN(partgeom, ord) END),
             coalesce(ST_Z(CASE WHEN is_bare THEN partgeom
                                ELSE ST_PointN(partgeom, ord) END)::text,'-')
             FROM (
               SELECT sg_row, part,
                      CASE WHEN ST_GeometryType(sg_geom) IN
                                ('ST_Point','ST_PointZ','ST_PointM','ST_PointZM')
                           THEN sg_geom ELSE ST_GeometryN(sg_geom, part) END AS partgeom,
                      ST_GeometryType(sg_geom) IN
                                ('ST_Point','ST_PointZ','ST_PointM','ST_PointZM') AS is_bare
               FROM (SELECT sg_row, sg_geom,
                            generate_series(1, ST_NumGeometries(sg_geom)) part
                     FROM %s) a
             ) s
             CROSS JOIN LATERAL generate_series(1, ST_NPoints(partgeom)) ord
             ORDER BY sg_row, part, ord;""" % tbl)
    db_pts = {}
    for l in coords.splitlines():
        f = l.split("\x1f")
        if len(f) != 6:
            continue
        if f[3] == "" or f[4] == "":
            db_pts.setdefault((int(f[0]), int(f[1])), []).append(None)
            continue
        db_pts.setdefault((int(f[0]), int(f[1])), []).append(
            (float(f[3]), float(f[4]),
             None if f[5] in ("-", "") else float(f[5])))

    geom_diffs = 0
    for i, (sr, gr) in enumerate(zip(sparts, grows), 1):
        row, nd, zm, ng, np_ = int(gr[0]), gr[1], gr[2], gr[3], gr[4]
        if sr is None:
            if ng != "-":
                diffs.append({"kind": "geom_null", "rec": i, "db_numgeom": ng})
                geom_diffs += 1
            continue
        want_nd = 3 if (stype in (11, 13, 23)) else 2
        if nd != str(want_nd):
            diffs.append({"kind": "ndims", "rec": i, "src": want_nd, "db": nd})
            geom_diffs += 1
        want_parts = len(sr) if stype in (3, 13, 23) else 1
        if ng != str(want_parts):
            diffs.append({"kind": "parts", "rec": i, "src": want_parts, "db": ng})
            geom_diffs += 1
            continue
        for pi, part in enumerate(sr, 1):
            got = db_pts.get((row, pi), [])
            if len(got) != len(part):
                diffs.append({"kind": "part_npoints", "rec": row, "part": pi,
                              "src": len(part), "db": len(got)})
                geom_diffs += 1
                continue
            for k, (sp, gp) in enumerate(zip(part, got), 1):
                if gp is None:
                    diffs.append({"kind": "point_null", "rec": row, "part": pi, "ord": k})
                    geom_diffs += 1
                    continue
                if sp[0] != gp[0] or sp[1] != gp[1]:
                    diffs.append({"kind": "xy", "rec": row, "part": pi, "ord": k,
                                  "src": sp[:2], "db": gp[:2]})
                    geom_diffs += 1
                if want_nd == 3:
                    sz = 0.0 if sp[2] is None else sp[2]
                    gz = 0.0 if gp[2] is None else gp[2]
                    if sz != gz:
                        diffs.append({"kind": "z", "rec": row, "part": pi, "ord": k,
                                      "src": sz, "db": gz})
                        geom_diffs += 1
    print("  几何: 部件数/每部件点数/逐顶点 XY%s 全部比对，差异 %d"
          % ("Z" if stype in (11, 13, 23) else "", geom_diffs))
    print("  差异总计: %d" % len(diffs))
    for d in diffs[:8]:
        print("    ", json.dumps(d, ensure_ascii=False)[:180])
    return {"suffix": suf, "records": len(srows), "fields": len(cols),
            "diffs": len(diffs), "ok": not diffs}


res = [check(s) for s in sys.argv[1:] or ["885c243c", "bad62dd5"]]
print("=" * 70)
print(json.dumps(res, ensure_ascii=False))
print("ALL_OK=" + str(all(r["ok"] for r in res)))
