"""Shapefile and DBF readers that return exactly what the bytes say.

These exist because the two readers in datamgmt/truth deliberately refuse the Z-bearing
shape types, and this batch contains two of them. Rather than special-case those two, the
record walk here covers every type this batch holds and reports, per record, the parts, the
per-part point counts, and the XY (and Z, and M when present) values.

Everything is read from the record bodies, not from the main header's declared type: a file
whose header says Polygon but holds Point records would load as garbage otherwise, and the
header is a claim about the file rather than a measurement of it.
"""
import struct

SHAPE = {0: "Null", 1: "Point", 3: "PolyLine", 5: "Polygon", 8: "MultiPoint",
         11: "PointZ", 13: "PolyLineZ", 15: "PolygonZ", 18: "MultiPointZ",
         21: "PointM", 23: "PolyLineM", 25: "PolygonM", 28: "MultiPointM",
         31: "MultiPatch"}


def read_shp_header(b):
    if len(b) < 100:
        raise ValueError("shp shorter than its 100-byte header")
    magic = struct.unpack_from(">i", b, 0)[0]
    if magic != 9994:
        raise ValueError("bad shp magic %r" % magic)
    return {"shape_type": struct.unpack_from("<I", b, 32)[0],
            "bbox": list(struct.unpack_from("<4d", b, 36)),
            "bytes": len(b)}


def iter_records(b):
    """Yield one dict per record with its shape type, parts and coordinates."""
    off = 100
    n = len(b)
    while off + 8 <= n:
        clen = struct.unpack_from(">I", b, off + 4)[0]
        cb = off + 8
        end = cb + clen * 2
        if end > n:
            raise ValueError("record %d runs past end of file" % (off // 2))
        st = struct.unpack_from("<I", b, cb)[0]
        rec = {"offset": cb, "content_bytes": clen * 2, "shape_type": st}
        if st == 0:
            rec.update(parts=[], xs=[], ys=[], zs=[])
        elif st == 1:
            x, y = struct.unpack_from("<2d", b, cb + 4)
            rec.update(parts=[1], xs=[x], ys=[y], zs=[])
        elif st == 11:
            x, y, z = struct.unpack_from("<3d", b, cb + 4)
            m = None
            if clen * 2 >= 4 + 24 + 8:
                m = struct.unpack_from("<d", b, cb + 4 + 24)[0]
            rec.update(parts=[1], xs=[x], ys=[y], zs=[z], ms=[m])
        elif st in (3, 5):
            nparts, npts = struct.unpack_from("<2I", b, cb + 36)
            pstart = cb + 44
            parts = list(struct.unpack_from("<%dI" % nparts, b, pstart))
            poff = pstart + nparts * 4
            xy = list(struct.unpack_from("<%dd" % (npts * 2), b, poff))
            rec.update(parts=parts, xs=xy[0::2], ys=xy[1::2], zs=[])
        elif st in (13, 15):
            nparts, npts = struct.unpack_from("<2I", b, cb + 36)
            pstart = cb + 44
            parts = list(struct.unpack_from("<%dI" % nparts, b, pstart))
            poff = pstart + nparts * 4
            xy = list(struct.unpack_from("<%dd" % (npts * 2), b, poff))
            zoff = poff + npts * 16 + 16
            zs = list(struct.unpack_from("<%dd" % npts, b, zoff))
            ms = None
            if end >= zoff + npts * 8 + 16 + npts * 8:
                ms = list(struct.unpack_from("<%dd" % npts, b, zoff + npts * 8 + 16))
            rec.update(parts=parts, xs=xy[0::2], ys=xy[1::2], zs=zs, ms=ms)
        elif st == 8:
            npts = struct.unpack_from("<I", b, cb + 36)[0]
            xy = list(struct.unpack_from("<%dd" % (npts * 2), b, cb + 40))
            rec.update(parts=[0], xs=xy[0::2], ys=xy[1::2], zs=[], count=npts)
        else:
            rec.update(parts=[], xs=[], ys=[], zs=[], unsupported=st)
        yield rec
        off = end


def wkt(rec, shape_type):
    """Render one record as WKT at full float precision.

    repr is used rather than a format string because it is the shortest text that parses
    back to the identical double; %.9f or %.15g would lose the low bits that the source
    carries and make the readback comparison unable to prove anything.
    """
    xs, ys, zs = rec["xs"], rec["ys"], rec["zs"]
    st = shape_type
    if st == 1 or st == 11:
        if st == 11:
            return "POINT Z (%r %r %r)" % (xs[0], ys[0], zs[0])
        return "POINT (%r %r)" % (xs[0], ys[0])
    if st == 8:
        # MULTIPOINT wraps the whole list in one bracket pair and each point in its own
        return "MULTIPOINT (%s)" % ",".join(
            "(%r %r)" % (x, y) for x, y in zip(xs, ys))
    # polyline / polygon share the layout: parts is a list of start indices
    pts = list(zip(xs, ys))
    starts = rec["parts"]
    rings = []
    for i, s in enumerate(starts):
        e = starts[i + 1] if i + 1 < len(starts) else len(pts)
        rings.append(pts[s:e])
    if st in (3, 13):
        seqs = []
        for r in rings:
            if st == 13:
                zsub = zs[starts[len(seqs)]:starts[len(seqs)] + len(r)]
                seqs.append("(" + ",".join("%r %r %r" % (x, y, z)
                                           for (x, y), z in zip(r, zsub)) + ")")
            else:
                seqs.append("(" + ",".join("%r %r" % (x, y) for x, y in r) + ")")
        # the column is MultiLineString for every polyline object, so even a one-part
        # record goes out as a one-element collection
        return ("MULTILINESTRING Z (" if st == 13 else "MULTILINESTRING (") \
            + ",".join(seqs) + ")"
    if st in (5, 15):
        seqs = []
        for r in rings:
            seqs.append("(" + ",".join("%r %r" % (x, y) for x, y in r) + ")")
        return ("MULTILINESTRING Z (" if st == 15 else "MULTILINESTRING (") \
            + ",".join(seqs) + ")"
    raise ValueError("no WKT rendering for shape type %d" % st)
