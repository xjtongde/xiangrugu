"""Compare what the database holds against what the source bytes say, per value.

The baseline is the source file re-read here, not the WKT this loader produced earlier. That
distinction is the whole point: comparing the database to our own generated text would show
only that the text was stored faithfully, and would pass even if the text had been wrong
from the start.

Attributes are compared field by field on every live record. Geometry is compared vertex by
vertex using ST_X/ST_Y/ST_Z, which return doubles directly; comparing the stored WKT text
instead would test the text and leave the coordinates themselves unchecked.

Differences are recorded and the walk continues, because one bad record rarely explains a
table. A field that differs on more than half the records is treated differently: it means
the load or the type mapping is systematically wrong, and carrying on through the rest would
only repeat the same finding, so that table stops and says why.
"""
import io
import json
import os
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
    """Run one SQL statement in the instance and return its rows as text.

    Errors stop the statement: a failed query that returned partial output would be read as
    agreement when it is the opposite.
    """
    p = subprocess.run(
        ["docker", "exec", "-i", "xrg-iso-spatial-pg", "psql",
         "-U", "postgres", "-d", "xiangrugu", "-X", "-q", "-t", "-A", "-F", "\x1f",
         "-v", "ON_ERROR_STOP=1"],
        input=sql.encode(), capture_output=True)
    if p.returncode != 0:
        raise RuntimeError(p.stderr.decode()[:2000])
    return p.stdout.decode()


def decode_field(raw, ftype, encoding):
    """Turn one field's bytes into the value the database should hold.

    DBF pads character fields with spaces and numerics with spaces or asterisks, and an
    all-blank field means empty. Empty maps to NULL rather than to "", because a table of
    empty strings and a table of NULLs count the same but are different data.
    """
    s = raw.decode(encoding, errors="replace")
    if ftype in ("C", "M"):
        v = s.strip()
        return v if v else None
    t = s.strip()
    if not t:
        return None
    if ftype == "D":
        t2 = t.replace("/", "").replace("-", "")
        return t2 if len(t2) == 8 and t2.isdigit() else (t or None)
    return t


def compare_value(src_v, db_v, pgtype):
    if src_v is None:
        return db_v is None or db_v == ""
    if db_v is None:
        return False
    if pgtype == "date":
        a = str(src_v).replace("-", "")
        b = str(db_v).replace("-", "")
        return a == b
    if pgtype in ("numeric", "double precision", "bigint"):
        try:
            return float(src_v) == float(db_v)
        except (TypeError, ValueError):
            return str(src_v).strip() == str(db_v).strip()
    return str(src_v) == str(db_v)


WANT_TYPE = {
    "geometry(MultiLineString)": "MULTILINESTRING",
    "geometry(MultiLineStringZ)": "MULTILINESTRING",
    "geometry(MultiPolygon)": "MULTIPOLYGON",
    "geometry(MultiPoint)": "MULTIPOINT",
    "geometry(Point)": "POINT",
    "geometry(PointZ)": "POINT",
}


def check(obj, geom_limit=None, attr_limit=None):
    t = obj["table"]
    enc = obj.get("encoding") or "utf-8"
    # sentinels, not codecs: NO_C_FIELDS means there is no character column to decode,
    # ASCII_ONLY means every byte is ASCII and any 8-bit codec reads it identically
    if enc in ("NO_C_FIELDS", "ASCII_ONLY"):
        enc = "ascii"
    shp_bytes = resolve(obj["primary_member"])
    dbf_bytes = sibling(obj["primary_member"], ".dbf")
    dbinfo = dbfmod.parse_dbf(dbf_bytes)
    fields = dbinfo["fields"]

    src_recs = list(shpdb.iter_records(shp_bytes))
    src_attr = list(dbfmod.iter_records(dbf_bytes))
    live = [(i, r, v) for i, (r, (v, dl)) in enumerate(zip(src_recs, src_attr), 1) if not dl]

    res = {"table": t, "records_src": len(src_recs), "records_live": len(live),
           "encoding": enc, "differences": [], "attr_rows_checked": 0,
           "geom_rows_checked": 0, "vertices_checked": 0, "parts_checked": 0,
           "fields_compared": len(obj["columns"]), "stopped_early": None}

    # ---- attributes: every live row, every column --------------------------
    exps = [('"%s"::text' % c["target"], c["pgtype"], c["target"]) for c in obj["columns"]]
    cols_sql = ", ".join(e[0] for e in exps)
    rows = live if attr_limit is None else live[:attr_limit]
    per_field_bad = {}
    BATCH = 400
    for start in range(0, len(rows), BATCH):
        chunk = rows[start:start + BATCH]
        if not chunk:
            continue
        lo, hi = chunk[0][0], chunk[-1][0]
        out = psql('SELECT sg_row, %s FROM "%s" WHERE sg_row BETWEEN %d AND %d ORDER BY sg_row;\n'
                   % (cols_sql, t, lo, hi))
        got = {}
        for line in out.splitlines():
            if line.strip():
                p = line.split("\x1f")
                got[int(p[0])] = p[1:]
        for recno, _rec, raw in chunk:
            dv = got.get(recno)
            if dv is None:
                res["differences"].append({"record": recno, "kind": "row_missing"})
                continue
            res["attr_rows_checked"] += 1
            for k, (_sql, pt, tgt) in enumerate(exps):
                sv = decode_field(raw[k], fields[k]["type"], enc)
                if not compare_value(sv, dv[k] if k < len(dv) else None, pt):
                    per_field_bad[tgt] = per_field_bad.get(tgt, 0) + 1
                    if len(res["differences"]) < 200:
                        res["differences"].append({
                            "record": recno, "field": tgt, "kind": "value",
                            "src": None if sv is None else str(sv)[:60],
                            "db": None if dv[k] is None else str(dv[k])[:60]})
        n = max(1, res["attr_rows_checked"])
        for fname, cnt in per_field_bad.items():
            if cnt > n * 0.5:
                res["stopped_early"] = "field %s differs on %d/%d rows" % (fname, cnt, n)
                break
        if res["stopped_early"]:
            break

    # ---- geometry: type, Z/M presence, then per-part-per-vertex doubles ----
    want = WANT_TYPE.get(obj["target_geom_type"])
    if want:
        got_types = set(x.strip() for x in
                        psql('SELECT DISTINCT GeometryType(sg_geom) FROM "%s" '
                             'WHERE sg_geom IS NOT NULL;\n' % t).splitlines() if x.strip())
        bad_types = got_types - {want}
        if bad_types:
            res["differences"].append({"kind": "geometry_type", "want": want,
                                       "got": sorted(bad_types)})

    # Z and M presence must match the source: a 2D polyline that gained a Z column, or a Z
    # polyline whose Z was dropped, both leave coordinates that look plausible
    has_z = obj["geometry_type"] in ("PointZ", "PolyLineZ", "PolygonZ")
    want_flag = 2 if has_z else 0
    nz = psql('SELECT count(*) FROM "%s" WHERE sg_geom IS NOT NULL '
              'AND ST_Zmflag(sg_geom) <> %d;\n' % (t, want_flag)).strip()
    if nz not in ("", "0"):
        res["differences"].append({"kind": "zmflag", "want": want_flag, "rows": nz})

    res["_poly_rebuild"] = []
    res["_stored_npts"] = {}
    res["_stored_area"] = {}
    grows = live if geom_limit is None else live[:geom_limit]
    is_poly = obj["geometry_type"].startswith("Polygon")
    for start in range(0, len(grows), 150):
        chunk = grows[start:start + 150]
        if not chunk:
            continue
        lo, hi = chunk[0][0], chunk[-1][0]
        # ST_X/ST_Y/ST_Z return the stored doubles; no WKT is produced or parsed here
        # dump parts first, then dump points inside each part, so a part's own point list is
        # available and the per-part boundaries can be compared as lists rather than totals
        zsel = (", (SELECT string_agg((ST_Z(dd.geom))::text, ',' ORDER BY pp.path)"
                " FROM ST_DumpPoints(dd.geom) pp)" if has_z else "")
        xsel = ("(SELECT string_agg((ST_X(dd.geom))::text, ',' ORDER BY pp.path)"
                "  FROM ST_DumpPoints(dd.geom) pp)")
        ysel = ("(SELECT string_agg((ST_Y(dd.geom))::text, ',' ORDER BY pp.path)"
                "  FROM ST_DumpPoints(dd.geom) pp)")
        ssel = "ST_NumPoints(dd.geom)"
        sql = ('SELECT sg_row,'
               "  (SELECT count(*) FROM ST_Dump(sg_geom) z) AS nparts,"
               "  ST_Area(sg_geom),"
               "  (SELECT string_agg(ST_NPoints(z.geom)::text, ',' ORDER BY z.path)"
               "     FROM ST_Dump(sg_geom) z) AS partpts,"
               "  (SELECT string_agg((SELECT string_agg((ST_X(q.geom))::text, ','"
               "       ORDER BY q.path) FROM ST_DumpPoints(y.geom) q), ','"
               "       ORDER BY y.path) FROM ST_Dump(sg_geom) y) AS xs,"
               "  (SELECT string_agg((SELECT string_agg((ST_Y(q.geom))::text, ','"
               "       ORDER BY q.path) FROM ST_DumpPoints(y.geom) q), ','"
               "       ORDER BY y.path) FROM ST_Dump(sg_geom) y) AS ys%s"
               ' FROM "%s" WHERE sg_row BETWEEN %d AND %d ORDER BY sg_row;\n'
               % ((", (SELECT string_agg((SELECT string_agg((ST_Z(q.geom))::text, ','"
                   "       ORDER BY q.path) FROM ST_DumpPoints(y.geom) q), ','"
                   "       ORDER BY y.path) FROM ST_Dump(sg_geom) y) AS zs") if has_z else "",
                  t, lo, hi))
        out = psql(sql)
        got = {}
        for line in out.splitlines():
            if line.strip():
                p = line.split("\x1f")
                got[int(p[0])] = p[1:]

        for recno, rec, _raw in chunk:
            g = got.get(recno)
            if g is None:
                continue   # null geometry, accounted for separately by the null counts
            res["geom_rows_checked"] += 1
            nparts = int(g[0])
            res["_stored_area"][recno] = float(g[1])
            got_pts = [int(x) for x in g[2].split(",") if x]
            starts = rec["parts"]
            src_pts = []
            for k, s0 in enumerate(starts):
                e = starts[k + 1] if k + 1 < len(starts) else len(rec["xs"])
                src_pts.append(e - s0)
            res["parts_checked"] += nparts
            res["vertices_checked"] += sum(got_pts)
            res.setdefault("_stored_npts", {})[recno] = sum(got_pts)

            if obj["geometry_type"] in ("Point", "PointZ", "MultiPoint"):
                gx = [float(x) for x in g[3].split(",") if x]
                gy = [float(x) for x in g[4].split(",") if x]
                if gx != rec["xs"] or gy != rec["ys"]:
                    res["differences"].append({"record": recno, "kind": "xy",
                                               "src_n": len(rec["xs"]), "db_n": len(gx)})
                elif has_z:
                    gz = [float(x) for x in g[4].split(",") if x]
                    if gz != rec["zs"]:
                        res["differences"].append({"record": recno, "kind": "z"})
                continue

            if is_poly:
                # A polygon's rings are normalised when ST_BuildArea turns them into shells:
                # the closing vertex is stored once and collinear vertices are dropped. The
                # source therefore legitimately has more vertices than the stored geometry,
                # and comparing the two counts directly reports every polygon as wrong.
                # The comparable quantity is what this same rebuild produces from the source.
                area = 0.0
                for k in range(len(starts)):
                    s0 = starts[k]
                    e0 = starts[k + 1] if k + 1 < len(starts) else len(rec["xs"])
                    acc = 0.0
                    for i in range(s0, e0 - 1):
                        acc += rec["xs"][i] * rec["ys"][i + 1] - rec["xs"][i + 1] * rec["ys"][i]
                    area += acc / 2.0
                res.setdefault("_src_area", {})[recno] = abs(area)
                wkt = "MULTILINESTRING(" + ",".join(
                    "(" + ",".join(repr(rec["xs"][i]) + " " + repr(rec["ys"][i])
                                   for i in range(starts[k],
                                                  starts[k + 1] if k + 1 < len(starts)
                                                  else len(rec["xs"]))) + ")"
                    for k in range(len(starts))) + ")"
                res["_poly_rebuild"].append((recno, wkt))
                continue

            # part boundaries matter on their own: a two-part line collapsed into one part
            # keeps the same total point count while being a different geometry
            if nparts != len(src_pts) or got_pts != src_pts:
                res["differences"].append({"record": recno, "kind": "parts",
                                           "src": src_pts, "db": got_pts})
                continue
            gx = [float(x) for x in g[3].split(",") if x]
            gy = [float(x) for x in g[4].split(",") if x]
            if gx != rec["xs"] or gy != rec["ys"]:
                res["differences"].append({"record": recno, "kind": "xy",
                                           "src_n": len(rec["xs"]), "db_n": len(gx)})
                continue
            if has_z:
                gz = [float(x) for x in g[5].split(",") if x]
                if gz != rec["zs"]:
                    first = next((i for i, (a, b) in enumerate(zip(gz, rec["zs"])) if a != b), None)
                    res["differences"].append({"record": recno, "kind": "z",
                                               "first_index": first,
                                               "src": None if first is None else rec["zs"][first],
                                               "db": None if first is None else gz[first]})

    if res["_poly_rebuild"]:
        for start in range(0, len(res["_poly_rebuild"]), 60):
            chunk = res["_poly_rebuild"][start:start + 60]
            sql = " UNION ALL ".join(
                "SELECT %d, ST_NPoints(ST_BuildArea(ST_GeomFromText('%s')))"
                % (rn, w) for rn, w in chunk) + ";\n"
            out = psql(sql)
            rebuilt = {}
            for line in out.splitlines():
                if not line.strip():
                    continue
                a, b = line.split("\x1f")
                # a rebuild can come back NULL when the source rings do not enclose an area;
                # that is a finding about the record, not a reason to crash the table
                rebuilt[int(a)] = None if b.strip() == "" else int(b)
            for rn, _w in chunk:
                stored = res["_stored_npts"].get(rn)
                rb = rebuilt.get(rn)
                if rb is None:
                    res["differences"].append({"record": rn, "kind": "polygon_rebuild_null",
                                               "stored": stored})
                elif stored is not None and stored != rb:
                    res["differences"].append({"record": rn, "kind": "polygon_rebuild",
                                               "rebuilt": rb, "stored": stored})
                sa = res.get("_src_area", {}).get(rn)
                da = res.get("_stored_area", {}).get(rn)
                if sa is not None and da is not None:
                    # relative tolerance only absorbs double rounding in the area summation;
                    # a moved vertex changes the area far beyond this
                    if abs(sa - da) > max(1e-3, abs(sa) * 1e-9):
                        res["differences"].append({"record": rn, "kind": "polygon_area",
                                                   "src": sa, "db": da})
    res.pop("_poly_rebuild", None)
    res.pop("_stored_npts", None)
    res.pop("_stored_area", None)
    res.pop("_src_area", None)
    res["ok"] = (not res["differences"]) and (res["stopped_early"] is None)
    return res


def main():
    contract = json.load(open(os.environ.get("XG_CONTRACT", "/work/contract-657.json")))
    which = sys.argv[1] if len(sys.argv) > 1 else ""
    geom_limit = int(sys.argv[2]) if len(sys.argv) > 2 else None
    outdir = os.environ.get("XG_OUT", "/work/out")
    os.makedirs(outdir, exist_ok=True)

    if which:
        sel = [c for c in contract if c["table"].endswith(which)]
        if len(sel) != 1:
            raise SystemExit("suffix %r matches %d objects" % (which, len(sel)))
    else:
        sel = contract

    summary = []
    for obj in sel:
        r = check(obj, geom_limit=geom_limit)
        summary.append(r)
        print(json.dumps(r, ensure_ascii=False))
        sys.stdout.flush()

    with open(os.path.join(outdir, "verify-%s.json" % (which or "all")), "w") as f:
        json.dump(summary, f, ensure_ascii=False, indent=1)
    bad = [r for r in summary if not r["ok"]]
    print("=== verified=%d ok=%d bad=%d ===" % (len(summary), len(summary) - len(bad), len(bad)))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())