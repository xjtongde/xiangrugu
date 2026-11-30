r"""Read the spatial candidates from their source bytes, without importing them anywhere.

Every number here comes from the file itself: geometry type and record count from the
.shp record headers walked to EOF, field layout and row count from the .dbf header, CRS
from the .prj text. The mapping's own claims are carried alongside but never used as the
source of a measurement - a proposal is what someone hoped the file was, and this run's
purpose is to establish what the file is.

The archive chain in primary_member is resolved the way the earlier batches resolved
theirs: the longest leading path that opens as a zip becomes the outer archive, and the
remainder is looked up inside it. A member that is itself a zip recurses, which is how
the harness data is nested.

Read-only and non-destructive: nothing is written except the JSON report.
"""
import hashlib
import io
import json
import os
import struct
import sys
import zipfile

sys.path.insert(0, "/work/repo")
from datamgmt.truth import dbf as dbfmod
from datamgmt.truth import shp as shpmod

ROOT = "/mnt/wd61workmetadata/usedata"
OUT = "/work/out"


def resolve(chain):
    """Return the bytes of the member named by a !-separated archive chain."""
    segs = chain.split("!")
    base = os.path.join(ROOT, segs[0])
    if not os.path.exists(base):
        raise FileNotFoundError(segs[0])
    if len(segs) == 1:
        return open(base, "rb").read()

    def lookup(z, relpath):
        names = z.namelist()
        cands = [n for n in names if n == relpath]
        if cands:
            return cands[0]
        cands = [n for n in names if n.replace("\\", "/") == relpath.replace("\\", "/")]
        if cands:
            return cands[0]
        low = relpath.lower().replace("\\", "/")
        cands = [n for n in names if n.replace("\\", "/").lower() == low]
        if cands:
            return cands[0]
        cands = [n for n in names
                 if n.replace("\\", "/").lower().endswith("/" + low)]
        return cands[0] if cands else None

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


def find_sibling(chain, suffix):
    """Resolve a component sitting next to primary_member, tolerating case differences."""
    head, _, last = chain.rpartition("/")
    target = last.rsplit(".", 1)[0] + suffix
    return resolve(head + "/" + target if head else target)


def probe(obj):
    """Measure one candidate. Each failure path names the first thing that was wrong."""
    rec = {
        "table": obj.get("candidate_table_name"),
        "carrier": obj.get("carrier"),
        "group_id": obj.get("group_id"),
        "primary_member": obj.get("primary_member"),
        "declared_shape_type": (obj.get("geometry_proposal") or {}).get("source_shape_type"),
        "declared_srid": (obj.get("geometry_proposal") or {}).get("srid"),
        "crs_approved": (obj.get("crs") or {}).get("crs_resolution_approved"),
    }
    try:
        shp_bytes = resolve(rec["primary_member"])
    except Exception as exc:
        rec["first_difference"] = "primary_member unresolvable: %s: %s" % (
            type(exc).__name__, exc)
        rec["readable"] = False
        return rec

    rec["shp_bytes"] = len(shp_bytes)
    rec["shp_sha256"] = hashlib.sha256(shp_bytes).hexdigest()

    try:
        h = shpmod.parse_shp(shp_bytes)
    except Exception as exc:
        rec["first_difference"] = "shp header: %s: %s" % (type(exc).__name__, exc)
        rec["readable"] = False
        return rec
    rec["shape_type"] = h["shape_type"]
    rec["shape_type_name"] = h["shape_type_name"]
    rec["shp_records"] = h["records"]
    rec["bbox"] = h["bbox"]

    # Walk the geometry once to prove the bodies parse, not just the header. A file can
    # have a valid header and unparseable record bodies; counting only the header would
    # report that file as fine.
    geom_error = None
    n_geom = 0
    try:
        for feat in shpmod.iter_features(shp_bytes):
            n_geom += 1
    except Exception as exc:
        geom_error = "%s: %s" % (type(exc).__name__, exc)
    rec["geom_walked"] = n_geom
    if geom_error:
        rec["geom_error"] = geom_error

    # .dbf
    try:
        dbf_bytes = find_sibling(rec["primary_member"], ".dbf")
        rec["dbf_bytes"] = len(dbf_bytes)
        rec["dbf_sha256"] = hashlib.sha256(dbf_bytes).hexdigest()
        d = dbfmod.parse_dbf(dbf_bytes)
        rec["dbf_records"] = d["records"]
        rec["dbf_fields"] = len(d["fields"])
        rec["dbf_field_list"] = [(f["name"], f["type"], f["length"], f["decimals"])
                                 for f in d["fields"]]
        rec["dbf_header_size"] = d["header_size"]
        rec["dbf_record_size"] = d["record_size"]
        rec["dbf_language_driver"] = d["language_driver"]
    except Exception as exc:
        rec["dbf_error"] = "%s: %s" % (type(exc).__name__, exc)
        dbf_bytes = None

    # components
    for ext, key in ((".shx", "shx"), (".prj", "prj"), (".cpg", "cpg"), (".qpj", "qpj")):
        try:
            blob = find_sibling(rec["primary_member"], ext)
            rec[key] = {"bytes": len(blob), "sha256": hashlib.sha256(blob).hexdigest()}
            if ext in (".prj", ".qpj"):
                rec[key]["text"] = blob.decode("latin-1")[:400]
        except Exception:
            rec[key] = None

    # first difference, in the order that decides importability
    fd = None
    if geom_error:
        fd = "geometry bodies unparseable: " + geom_error
    elif rec.get("dbf_error"):
        fd = rec["dbf_error"]
    elif rec.get("dbf_records") != rec["shp_records"]:
        fd = "shp_records %s != dbf_records %s" % (
            rec["shp_records"], rec.get("dbf_records"))
    elif rec.get("dbf_records") is None:
        fd = "no .dbf"
    rec["first_difference"] = fd
    rec["readable"] = fd is None
    return rec


def main():
    mapping = json.load(open(os.path.join(
        "/work/repo/datamgmt/contracts/releases/2026-10-06-bootstrap/"
        "import-package/spatial/object-mapping.json")))
    objs = [o for o in mapping["proposed_objects"]
            if o["carrier"] in ("shapefile", "shapefile_partial_no_dbf")]
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else 0
    if limit:
        objs = objs[:limit]
    out = []
    for i, o in enumerate(objs, 1):
        r = probe(o)
        out.append(r)
        size = r.get("shp_records")
        print("[%3d/%d] %-58s %-16s rec=%-7s %s"
              % (i, len(objs), (r["table"] or "")[:58], r.get("shape_type_name") or "-",
                 size if size is not None else "-", r.get("first_difference") or "OK"))
    json.dump(out, open(os.path.join(OUT, "spatial-probe.json"), "w"),
              ensure_ascii=False, indent=1)
    ok = sum(1 for r in out if r["readable"])
    print()
    print("probed %d   readable %d   not readable %d"
          % (len(out), ok, len(out) - ok))


if __name__ == "__main__":
    main()
