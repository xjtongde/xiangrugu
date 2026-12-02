"""Load one object into the isolated instance and read it straight back.

The comparison this supports is between two independent readings of the same source bytes:
what PostgreSQL gives back after storing, and what this file's own parser extracts directly.
It is deliberately not a comparison against the WKT text we sent - that would only show the
text made the round trip, which is true even if the text was wrong.

Rows are matched by a load-time row number rather than by any attribute, because attribute
values are not unique across these files and a join on them would silently compare the
wrong pair while reporting success.
"""
import io
import json
import os
import struct
import sys
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.environ.get("XG_REPO", "/work/repo"))
from datamgmt.truth import dbf as dbfmod
import shpdb

ROOT = "/mnt/wd61workmetadata/usedata"
GT = {"Point": "Point", "MultiPoint": "MultiPoint", "Polygon": "Polygon",
      "PolyLine": "LineString", "PointZ": "PointZ", "PolyLineZ": "LineStringZ"}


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


def copy_val(s):
    """Escape a value for COPY text format, which has no quoting but treats \\ specially."""
    if isinstance(s, bytes):
        s = s.decode("latin-1")
    return (s.replace("\\", "\\\\").replace("\x1f", "")
             .replace("\n", "\\n").replace("\r", "\\r"))


def sql_str(s):
    if isinstance(s, bytes):
        s = s.decode("latin-1")
    return "'" + s.replace("'", "''") + "'"


def nullif_empty(v):
    # numeric fields arrive as bytes; decode first so emptiness and quoting both work
    if isinstance(v, bytes):
        v = v.decode("latin-1")
    v = v.strip()
    if not v:
        return "\\N"
    return copy_val(v)


def emit(obj, outdir, copy_path, copy_path_remote="/tmp/copy.tsv"):
    """Write the DDL, the COPY payload and the follow-up SQL for one object."""
    t = obj["table"]
    gt = obj["target_geom_type"]
    cols = obj["columns"]
    ddl = ["DROP TABLE IF EXISTS %s;" % t,
           "CREATE TABLE %s (" % t,
           "  sg_row integer PRIMARY KEY,",
           "  sg_wkt text,",
           "  sg_geom %s" % gt]
    for c in cols:
        ddl.append("  ,%s %s" % (c["target"], c["pgtype"]))
    ddl.append(");")
    with open(os.path.join(outdir, "ddl.sql"), "w") as f:
        f.write("\n".join(ddl) + "\n")
    with open(os.path.join(outdir, "copy.sql"), "w") as f:
        names = ["sg_row", "sg_wkt"] + [c["target"] for c in cols]
        f.write("\\copy %s (%s) FROM '%s' WITH (FORMAT text, DELIMITER E'\\x1f')\n"
                % (t, ", ".join(names), copy_path_remote))
    with open(os.path.join(outdir, "post.sql"), "w") as f:
        # sg_wkt holds the source's own ring/line text; sg_geom is what PostGIS builds from
        # it. For rings the build is ST_BuildArea, which decides which rings are shells from
        # their nesting rather than their winding, because these files do not follow the
        # convention that winding alone marks a ring as a hole.
        if obj["geometry_type"] in ("Polygon", "PolygonZ"):
            # build row by row so a ring set that GEOS cannot assemble costs one row, not the
            # table; the failures are surfaced as NULL and counted, never silently dropped
            f.write("DO $$\nDECLARE r record;\nBEGIN\n")
            f.write("  FOR r IN SELECT sg_row FROM %s WHERE sg_wkt IS NOT NULL LOOP\n" % t)
            f.write("    BEGIN\n")
            f.write("      UPDATE %s SET sg_geom = ST_BuildArea(ST_GeomFromText(sg_wkt))"
                    " WHERE sg_row = r.sg_row;\n" % t)
            f.write("    EXCEPTION WHEN OTHERS THEN\n")
            f.write("      UPDATE %s SET sg_geom = NULL WHERE sg_row = r.sg_row;\n" % t)
            f.write("    END;\n  END LOOP;\nEND $$;\n")
        else:
            f.write("UPDATE %s SET sg_geom = ST_GeomFromText(sg_wkt);\n" % t)

    shp = resolve(obj["primary_member"])
    dbfb = sibling(obj["primary_member"], ".dbf")
    d = dbfmod.parse_dbf(dbfb)
    enc = obj["encoding"]
    use_enc = enc if enc not in ("NO_C_FIELDS", "ASCII_ONLY", "GB18030") else (
        "gb18030" if enc == "GB18030" else "latin-1")

    recs = list(shpdb.iter_records(shp))
    rows = []
    undecodable = []
    for i, (rec, (vals, deleted)) in enumerate(
            zip(recs, dbfmod.iter_records(dbfb)), 1):
        if deleted:
            continue
        # geometry: the Z flags come from the record's own type code. A record with no
        # parts carries no geometry at all, and writing an empty geometry there would claim
        # the opposite, so it becomes NULL and is counted separately after loading.
        if rec["shape_type"] == 0 or not rec["xs"]:
            w = None
        else:
            w = shpdb.wkt(rec, rec["shape_type"])
        fields = ["%d" % (len(rows) + 1),
                  "\\N" if w is None else copy_val(w)]
        for f, v in zip(d["fields"], vals):
            if f["type"] == "C":
                raw = v.strip()
                if not raw:
                    fields.append("\\N")
                else:
                    if use_enc in ("big5", "gb18030", "utf-8"):
                        try:
                            s = raw.decode(use_enc)
                            fields.append(copy_val(s))
                        except UnicodeDecodeError as exc:
                            # A decode failure means the field is not text in this encoding.
                            # Substituting U+FFFD would write a character that no source byte
                            # produced, so the raw bytes are kept verbatim behind a marker
                            # instead: the value is recoverable, and the record is listed.
                            fields.append(copy_val("\\x:" + raw.hex().upper()))
                            undecodable.append({
                                "record": len(rows) + 1, "field": f["name"],
                                "encoding": use_enc, "bytes_hex": raw.hex().upper(),
                                "error": str(exc)[:120]})
                    else:
                        s = raw.decode("latin-1")
                        fields.append(copy_val(s))
            else:
                fields.append(nullif_empty(v))
        rows.append("\x1f".join(fields))
    with open(copy_path, "w") as f:
        f.write("\n".join(rows) + "\n")
    if undecodable:
        with open(os.path.join(outdir, "undecodable.json"), "w") as f:
            json.dump({"table": t, "encoding": use_enc,
                       "count": len(undecodable), "fields": undecodable},
                      f, ensure_ascii=False, indent=1)
    return {"table": t, "rows": len(rows), "geom_type": gt,
            "records_in_shp": len(recs), "undecodable": len(undecodable)}


def main():
    contract = json.load(open(os.environ.get("XG_CONTRACT", "/work/contract-657.json")))
    which = sys.argv[1] if len(sys.argv) > 1 else ""
    outdir = os.environ.get("XG_OUT", "/work/out")
    if which:
        contract = [c for c in contract if c["table"].endswith(which)]
        if not contract:
            raise SystemExit("no object matches suffix %r" % which)
        if len(contract) > 1:
            raise SystemExit("suffix %r matches %d objects" % (which, len(contract)))
    info = []
    for obj in contract:
        os.makedirs(outdir, exist_ok=True)
        r = emit(obj, outdir, os.path.join(outdir, "copy.tsv"))
        info.append(r)
        print("--TABLE %s" % r["table"])
        print("prepared %-14s %-22s rows=%d shp=%d"
              % (r["table"][-14:], r["geom_type"], r["rows"], r["records_in_shp"]))
    json.dump(info, open(os.path.join(outdir, "prepared.json"), "w"),
              ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
