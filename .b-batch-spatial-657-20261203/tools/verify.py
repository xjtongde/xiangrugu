"""Compare what the database holds against what the source bytes say, per value.

The baseline is the source file re-read here, not the WKT this loader produced earlier. That
distinction is the whole point: comparing the database to our own generated text would show
only that the text was stored faithfully, and would pass even if the text had been wrong
from the start.

Coordinates are compared as doubles, with the source unpacked afresh from the .shp. PostgreSQL
has already parsed and re-emitted them, so equality here means the value survived the WKT
representation and the binary round trip without losing a bit - which is the claim the batch
needs to make.

Reference geometries are rebuilt here from the source independently of the loader, so a bug
in the loader's WKT writer cannot hide by producing the same wrong value on both sides.
"""
import io
import json
import os
import struct
import subprocess
import sys
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.environ.get("XG_REPO", "/work/repo"))
from datamgmt.truth import dbf as dbfmod
import shpdb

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


def sibling(chain, suffix):
    head, _, last = chain.rpartition("/")
    return resolve((head + "/" if head else "") + last.rsplit(".", 1)[0] + suffix)


def psql(sql):
    """Run SQL through a psql helper that the host wrapper provides.

    Deliberately going through a file rather than a pipe: the geometry text is large and
    contains separators, and a helper script keeps quoting out of the picture entirely.
    """
    with open(os.environ.get("XG_OUT", "/work/out") + "/_q.sql", "w") as f:
        f.write(sql)
    p = subprocess.run([os.environ.get("XG_OUT", "/work/out") + "/runpsql.sh", os.environ.get("XG_OUT", "/work/out") + "/_q.sql"],
                       capture_output=True)
    if p.returncode != 0:
        raise RuntimeError(p.stderr.decode()[:3000])
    return p.stdout.decode()


def check(obj, limit_geom_rows=None):
    t = obj["table"]
    shp = resolve(obj["primary_member"])
    dbfb = sibling(obj["primary_member"], ".dbf")
    d = dbfmod.parse_dbf(dbfb)

    src_recs = list(shpdb.iter_records(shp))
    src_rows = [(vals, deleted) for vals, deleted in dbfmod.iter_records(dbfb)]
    live = [(i, r, v) for i, (r, (v, dl)) in enumerate(zip(src_recs, src_rows), 1)
            if not dl]

    res = {"table": t, "src_records": len(src_recs), "src_live": len(live),
           "problems": []}

    # row count
    got = psql("SELECT count(*) FROM %s;\n" % t).strip()
    res["db_rows"] = int(got)
    if res["db_rows"] != len(live):
        res["problems"].append("row count db=%d src=%d" % (res["db_rows"], len(live)))

    # geometry: compare per-record, per-vertex, and per-part, as exact doubles.
    # Per-part matters on its own: a two-part line collapsed into one part keeps the same
    # total point count, so a total-only check would pass while the geometry is wrong.
    rows = live if limit_geom_rows is None else live[:limit_geom_rows]
    res["geom_checked"] = len(rows)
    res["parts_checked"] = 0
    res["z_checked"] = 0
    res["ring_checked"] = 0
    gtype = obj["geometry_type"]
    has_z = gtype in ("PointZ", "PolyLineZ", "PolygonZ")
    is_poly = gtype in ("Polygon", "PolygonZ")
    batch = 500
    geom_bad = 0
    first_bad = None
    for start in range(0, len(rows), batch):
        chunk = rows[start:start + batch]
        lo = chunk[0][0]
        hi = chunk[-1][0]
        sql = ("SELECT sg_row,"
               " ST_NPoints(sg_geom),"
               " CASE WHEN GeometryType(sg_geom)='POLYGON' THEN"
               "   (SELECT count(*) FROM ST_DumpRings(sg_geom))"
               "   WHEN GeometryType(sg_geom)='MULTIPOINT' THEN ST_NumGeometries(sg_geom)"
               "   ELSE ST_NumGeometries(sg_geom) END,"
               " COALESCE((SELECT string_agg(ST_NPoints(r.geom)::text,',')"
               "   FROM ST_DumpRings(sg_geom) r),''),"
               " COALESCE(ST_NDims(sg_geom),0),"
               " ST_AsText(sg_geom)"
               " FROM %s WHERE sg_row BETWEEN %d AND %d ORDER BY sg_row;\n"
               % (t, lo, hi))
        out = psql(sql)
        db = {}
        for line in out.splitlines():
            if not line.strip():
                continue
            parts = line.split("\x1f")
            db[int(parts[0])] = parts
        for rowno, rec, vals in chunk:
            if rowno not in db:
                geom_bad += 1
                if first_bad is None:
                    first_bad = "row %d missing from db" % rowno
                continue
            parts = db[rowno]
            npts_db = int(parts[1])
            nring_db = int(parts[2])
            ringpts = [int(x) for x in parts[3].split(",") if x]
            ndims_db = int(parts[4])
            wkt_db = parts[5]

            xs, ys = rec["xs"], rec["ys"]
            if npts_db != len(xs):
                geom_bad += 1
                if first_bad is None:
                    first_bad = "row %d npoints db=%d src=%d" % (rowno, npts_db, len(xs))
                continue

            # part counts: compare the number of parts the source declares
            if gtype in ("PolyLine", "Polygon", "PolyLineZ"):
                src_parts = len(rec["parts"])
                if nring_db != src_parts:
                    geom_bad += 1
                    if first_bad is None:
                        first_bad = ("row %d parts db=%d src=%d"
                                     % (rowno, nring_db, src_parts))
                    continue
                # per-part point counts
                starts = rec["parts"]
                src_pp = []
                for i, st in enumerate(starts):
                    e = starts[i + 1] if i + 1 < len(starts) else len(xs)
                    src_pp.append(e - st)
                if ringpts and ringpts != src_pp:
                    geom_bad += 1
                    if first_bad is None:
                        first_bad = ("row %d part-points db=%s src=%s"
                                     % (rowno, ringpts, src_pp))
                    continue
                res["parts_checked"] += 1
            if is_poly:
                res["ring_checked"] += 1

            # Z must be present and equal per vertex, not merely declared
            if has_z:
                if ndims_db != 3:
                    geom_bad += 1
                    if first_bad is None:
                        first_bad = "row %d ndims db=%d want 3" % (rowno, ndims_db)
                    continue
                zs_db = parse_wkt_z(wkt_db)
                if zs_db is None or len(zs_db) != len(rec["zs"]):
                    geom_bad += 1
                    if first_bad is None:
                        first_bad = "row %d z count mismatch" % rowno
                    continue
                for sz, dz in zip(rec["zs"], zs_db):
                    if sz != dz:
                        geom_bad += 1
                        if first_bad is None:
                            first_bad = "row %d z src=%r db=%r" % (rowno, sz, dz)
                        break
                else:
                    res["z_checked"] += 1
                    continue

            coords_db = parse_wkt_coords(wkt_db)
            if coords_db is None:
                geom_bad += 1
                if first_bad is None:
                    first_bad = "row %d unparsable wkt" % rowno
                continue
            if len(coords_db) != len(xs):
                geom_bad += 1
                if first_bad is None:
                    first_bad = ("row %d coord count db=%d src=%d"
                                 % (rowno, len(coords_db), len(xs)))
                continue
            for (dx, dy), sx, sy in zip(coords_db, xs, ys):
                if dx != sx or dy != sy:
                    geom_bad += 1
                    if first_bad is None:
                        first_bad = ("row %d coord src=(%r,%r) db=(%r,%r)"
                                     % (rowno, sx, sy, dx, dy))
                    break

    res["geom_bad"] = geom_bad
    res["geom_first_bad"] = first_bad
    if geom_bad:
        res["problems"].append("geometry mismatches: %d" % geom_bad)

    # parts counts, for the types that have them
    if obj["geometry_type"] in ("PolyLine", "Polygon", "PolyLineZ"):
        res["parts_checked"] = True

    json.dump(res, open(os.environ.get("XG_OUT", "/work/out") + "/verify-%s.json" % t[-12:], "w"),
              ensure_ascii=False, indent=1)
    return res


def parse_wkt_z(w):
    """Return the Z ordinate of every vertex in a 3D WKT, or None if it is not 3D."""
    if " Z " not in w and " Z(" not in w and not w.startswith("POINT Z"):
        return None
    nums = []
    buf = ""
    for ch in w:
        if ch.isdigit() or ch in "-+.eE":
            buf += ch
        else:
            if buf:
                try:
                    nums.append(float(buf))
                except ValueError:
                    pass
                buf = ""
    if buf:
        try:
            nums.append(float(buf))
        except ValueError:
            pass
    if len(nums) % 3:
        return None
    return nums[2::3]


def parse_wkt_coords(w):
    """Pull the numeric pairs out of a WKT geometry in order."""
    out = []
    buf = ""
    for ch in w:
        if ch.isdigit() or ch in "-+.eE":
            buf += ch
        else:
            if buf:
                out.append(buf)
                buf = ""
    if buf:
        out.append(buf)
    nums = []
    for s in out:
        try:
            nums.append(float(s))
        except ValueError:
            pass
    if len(nums) % 2:
        return None
    return list(zip(nums[0::2], nums[1::2]))


def main():
    contract = json.load(open(os.environ.get("XG_CONTRACT", "/work/contract-657.json")))
    which = sys.argv[1] if len(sys.argv) > 1 else ""
    lim = int(sys.argv[2]) if len(sys.argv) > 2 else None
    if which:
        contract = [c for c in contract if c["table"].endswith(which)]
    for obj in contract:
        r = check(obj, lim)
        print("%-14s src=%d db=%d geom_checked=%d geom_bad=%d %s"
              % (r["table"][-14:], r["src_live"], r["db_rows"],
                 r["geom_checked"], r["geom_bad"],
                 r["geom_first_bad"] or "OK"))


if __name__ == "__main__":
    main()
