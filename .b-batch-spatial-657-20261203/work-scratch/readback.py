#!/usr/bin/env python3
"""Read the loaded schema back against source bytes: attributes, coordinates, parts, dimensions.

The baseline for every object is the source archive plus the contract, never the payload that
was written. A payload is what the loader believed; the archive is what the data is.
"""
import io
import json
import os
import struct
import subprocess
import sys
import zipfile

ROOT = "/mnt/wd61workmetadata/usedata"
NT = "/opt/mydocker/xiangrugu/data/var/b-batch/spatial-657-20261203"
SCHEMA = sys.argv[1] if len(sys.argv) > 1 else "r72b"
ONLY = sys.argv[2] if len(sys.argv) > 2 else ""

WL = json.load(open("/tmp/release-72-whitelist.json"))["objects"]
BASE = {r["suffix"]: r for r in json.load(open("/tmp/empty-baseline.json"))}
WL.sort(key=lambda o: o["table"])
if ONLY:
    WL = [o for o in WL if o["table"][-8:] == ONLY]

ENCMAP = {"NO_C_FIELDS": "ascii", "ASCII_ONLY": "ascii"}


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


def dbf_rows(raw, enc):
    nrec = struct.unpack("<I", raw[4:8])[0]
    hlen = struct.unpack("<H", raw[8:10])[0]
    rlen = struct.unpack("<H", raw[10:12])[0]
    fields, off = [], 32
    while raw[off] != 0x0D:
        fields.append((raw[off:off + 11].split(b"\x00")[0].decode("ascii"),
                       chr(raw[off + 11]), raw[off + 16]))
        off += 32
    out, pos = [], hlen
    for _ in range(nrec):
        rec = raw[pos:pos + rlen]
        pos += rlen
        row, cur = {}, 1
        for name, ftype, flen in fields:
            cell = rec[cur:cur + flen]
            cur += flen
            try:
                txt = cell.decode(enc).strip()
            except UnicodeDecodeError:
                # the loader stored the raw bytes behind a marker; reproduce that exact form
                txt = "\\x:" + cell.strip().hex().upper()
            row[name.lower()] = txt if txt else None
        out.append(row)
    return out


def shp_records(raw):
    """Yield per record either None (null shape) or a list of parts, each a list of (x,y,z)."""
    stype = struct.unpack("<i", raw[32:36])[0]
    pos, out = 100, []
    while pos + 8 <= len(raw):
        clen = struct.unpack(">i", raw[pos + 4:pos + 8])[0] * 2
        body = raw[pos + 8:pos + 8 + clen]
        pos += 8 + clen
        st = struct.unpack("<i", body[0:4])[0]
        if st == 0:
            out.append(None)
        elif st in (1, 11, 21):
            x, y = struct.unpack("<2d", body[4:20])
            z = struct.unpack("<d", body[20:28])[0] if st in (11, 21) else None
            out.append([[(x, y, z)]])
        elif st in (3, 13, 23):
            nparts, npts = struct.unpack("<2i", body[36:44])
            parts = struct.unpack("<%di" % nparts, body[44:44 + 4 * nparts])
            base = 44 + 4 * nparts
            pts = [struct.unpack("<2d", body[base + 16 * i:base + 16 * i + 16]) for i in range(npts)]
            zs = None
            if st in (13, 23):
                zb = base + 16 * npts + 16
                zs = [struct.unpack("<d", body[zb + 8 * i:zb + 8 * i + 8])[0] for i in range(npts)]
            res = []
            for pi in range(nparts):
                s = parts[pi]
                e = parts[pi + 1] if pi + 1 < nparts else npts
                res.append([(pts[i][0], pts[i][1], zs[i] if zs else None) for i in range(s, e)])
            out.append(res)
        elif st in (8, 18, 28):
            npts = struct.unpack("<i", body[36:40])[0]
            base = 40
            pts = [struct.unpack("<2d", body[base + 16 * i:base + 16 * i + 16]) for i in range(npts)]
            out.append([[(p[0], p[1], None) for p in pts]])
        else:
            out.append("UNSUPPORTED_%d" % st)
    return stype, out


def psql(sql):
    p = subprocess.run(["docker", "exec", "-i", "xrg-iso-spatial-pg", "psql", "-U", "postgres",
                        "-d", "xiangrugu", "-X", "-q", "-t", "-A", "-F", "\x1f",
                        "-v", "ON_ERROR_STOP=1"], input=sql.encode(), capture_output=True)
    if p.returncode != 0:
        raise RuntimeError(p.stderr.decode()[:400])
    return p.stdout.decode()


results = []
for o in WL:
    suf, tbl = o["table"][-8:], o["table"]
    q = "%s.\"%s\"" % (SCHEMA, tbl)
    rec = {"suffix": suf, "table": tbl, "contract_records": o["records"],
           "expected_null": BASE[suf]["null_shapes"]}
    try:
        enc = ENCMAP.get(o["encoding"], o["encoding"])
        chain = o["primary_member"]
        if not chain.lower().endswith(".shp"):
            chain = chain.rsplit(".", 1)[0] + ".shp"
        shp = resolve(chain)
        dbf = resolve(chain[:-4] + ".dbf")
        srows = dbf_rows(dbf, enc)
        stype, srecs = shp_records(shp)

        cols = psql("SELECT string_agg(attname, E'\\x1f' ORDER BY attnum) FROM pg_attribute "
                    "WHERE attrelid='%s'::regclass AND attnum>0 AND NOT attisdropped "
                    "AND attname NOT IN ('sg_row','sg_wkt','sg_geom');" % q).strip().split("\x1f")
        blob = psql("SELECT %s FROM %s ORDER BY sg_row;" % (", ".join(cols), q))
        drows = [l.split("\x1f") for l in blob.splitlines() if l.count("\x1f") == len(cols) - 1]

        attr_diff = 0
        for i, (s, d) in enumerate(zip(srows, drows), 1):
            for ci, cname in enumerate(cols):
                sv, dv = s.get(cname), d[ci] if d[ci] != "" else None
                if sv is None and dv is None:
                    continue
                if sv is not None and dv is not None:
                    if sv == dv:
                        continue
                    # DBF stores dates as YYYYMMDD; a date column reads back as YYYY-MM-DD,
                    # so the separator must be ignored or every date looks different
                    if sv.replace("-", "") == dv.replace("-", ""):
                        continue
                    try:
                        if float(sv) == float(dv):
                            continue
                    except ValueError:
                        pass
                attr_diff += 1
                if attr_diff <= 3:
                    rec.setdefault("attr_samples", []).append(
                        {"rec": i, "field": cname, "src": sv, "db": dv})

        meta = psql("""SELECT sg_row, coalesce(ST_NDims(sg_geom)::text,'-'),
                       coalesce(ST_Zmflag(sg_geom)::text,'-'),
                       coalesce(ST_NumGeometries(sg_geom)::text,'-'),
                       ST_IsValid(sg_geom)
                       FROM %s ORDER BY sg_row;""" % q)
        mrows = [l.split("\x1f") for l in meta.splitlines() if l.count("\x1f") == 4]
        # components are extracted in one statement per object to keep memory bounded
        coords = psql("""SELECT sg_row, part, ord, ST_X(pt), ST_Y(pt), coalesce(ST_Z(pt)::text,'')
FROM (
  SELECT sg_row, part, ord,
         CASE WHEN gt IN ('ST_Point','ST_PointZ','ST_PointM','ST_PointZM') THEN g
              WHEN gt IN ('ST_MultiPoint','ST_MultiPointZ','ST_MultiPointM','ST_MultiPointZM')
                   THEN ST_GeometryN(g, ord)
              ELSE ST_PointN(ST_GeometryN(g, part), ord) END AS pt
  FROM (
    SELECT sg_row, g, gt, part, ord
    FROM (SELECT sg_row, sg_geom g, ST_GeometryType(sg_geom) gt,
                 generate_series(1, ST_NumGeometries(sg_geom)) part FROM %s) x
    CROSS JOIN LATERAL generate_series(1, ST_NPoints(
      CASE WHEN gt IN ('ST_Point','ST_PointZ','ST_PointM','ST_PointZM') THEN g
           WHEN gt IN ('ST_MultiPoint','ST_MultiPointZ','ST_MultiPointM','ST_MultiPointZM')
                THEN g
           ELSE ST_GeometryN(g, part) END)) ord
  ) y
) w ORDER BY sg_row, part, ord;""" % q)
        gpts = {}
        for l in coords.splitlines():
            f = l.split("\x1f")
            if len(f) != 6 or f[3] == "":
                continue
            gpts.setdefault((int(f[0]), int(f[1])), []).append(
                (float(f[3]), float(f[4]), None if f[5] == "" else float(f[5])))

        geom_diff = 0
        for i, (sr, mr) in enumerate(zip(srecs, mrows), 1):
            row, nd, zm, ng, valid = int(mr[0]), mr[1], mr[2], mr[3], mr[4]
            if sr is None:
                if ng != "-":
                    geom_diff += 1
                continue
            want_nd = str(3 if stype in (11, 13, 23, 18, 28) else 2)
            if nd != want_nd:
                geom_diff += 1
                if geom_diff <= 3:
                    rec.setdefault("geom_samples", []).append(
                        {"rec": row, "kind": "ndims", "src": want_nd, "db": nd})
            if ng != str(len(sr)):
                geom_diff += 1
                if geom_diff <= 3:
                    rec.setdefault("geom_samples", []).append(
                        {"rec": row, "kind": "parts", "src": len(sr), "db": ng})
                continue
            for pi, part in enumerate(sr, 1):
                got = gpts.get((row, pi), [])
                if len(got) != len(part):
                    geom_diff += 1
                    if geom_diff <= 3:
                        rec.setdefault("geom_samples", []).append(
                            {"rec": row, "kind": "npoints", "part": pi,
                             "src": len(part), "db": len(got)})
                    continue
                for k, (sp, gp) in enumerate(zip(part, got), 1):
                    bad = sp[0] != gp[0] or sp[1] != gp[1]
                    if want_nd == "3":
                        bad = bad or (sp[2] or 0.0) != (gp[2] or 0.0)
                    if bad:
                        geom_diff += 1
                        if geom_diff <= 3:
                            rec.setdefault("geom_samples", []).append(
                                {"rec": row, "kind": "coord", "part": pi, "ord": k,
                                 "src": sp, "db": gp})

        live = psql("SELECT count(*) || '|' || count(sg_geom) || '|' || "
                    "coalesce(sum(ST_NPoints(sg_geom)),0) FROM %s;" % q).strip().split("|")
        rec.update({"src_records": len(srows), "db_rows": int(live[0]),
                    "db_geom": int(live[1]), "db_vertices": int(live[2]),
                    "fields": len(cols), "attr_diffs": attr_diff, "geom_diffs": geom_diff,
                    "ok": (attr_diff == 0 and geom_diff == 0
                           and int(live[0]) == o["records"]
                           and int(live[1]) == o["records"] - BASE[suf]["null_shapes"])})
    except Exception as e:
        rec.update({"ok": False, "error": "%s: %s" % (type(e).__name__, str(e)[:160])})
    results.append(rec)
    print("%s rec=%-5d attr=%-3d geom=%-3d rows=%-5d geomrows=%-5d ok=%s %s"
          % (suf, o["records"], rec.get("attr_diffs", -1), rec.get("geom_diffs", -1),
             rec.get("db_rows", -1), rec.get("db_geom", -1), rec["ok"], rec.get("error", "")))

json.dump(results, open("/tmp/readback-%s.json" % SCHEMA, "w"), ensure_ascii=False, indent=1)
ok = sum(1 for r in results if r["ok"])
print("\n通过 %d / %d   记录合计 %d" % (ok, len(results),
                                   sum(r.get("db_rows", 0) for r in results if r["ok"])))
print("ALL_OK=" + str(ok == len(results)))
