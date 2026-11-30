#!/usr/bin/env python3
"""Tabular (harv) loader chain -- first batch: 12 standalone TSV/CSV + 5 retained .tab.

Built for the block2 tabular batch. Inherits the four hard constraints bought with
real failures on the cbdb chain; a "new chain" is not a licence to re-learn them:

  1. NULL vs '' (B3). Readback goes json_agg -> encode(convert_to(...,'UTF8'),'base64')
     -> strip psql soft-wrap per physical line -> json.loads. psql -tA --csv renders
     SQL NULL and '' identically, which silently turned empty c_notes into NULLs.
  2. TSV escaping (C3). esc() escapes BACKSLASH FIRST, then TAB/CR/LF. COPY text
     format treats backslash as its own escape character, so a value ending in a
     literal backslash swallows the following TAB.
  3. Empty payload. A 0-row table must NOT go through copy_from: that helper appends
     a newline when the text does not end in one, turning a 0-byte payload into one
     blank line, which COPY reads as a row of empty strings.
  4. Timeouts. SET LOCAL goes immediately after BEGIN, before the first DDL, and is
     then READ BACK and compared; SET LOCAL outside a transaction block only WARNs and
     still returns success.

Encoding is decided from BYTES, never from metadata. The metadata in
tabular/object-mapping.json carries encoding_strict_ok, but latin-1 decodes every byte
sequence, so "latin-1" is the absence of a result, not a result. tib19pdb_orig.txt is
labelled latin-1 there and is really cp1251; we prove that by testing rival Cyrillic
codecs and reading the decoded text semantics, not by "which one does not raise".

BOM is stripped per file. Some .tab carriers carry a UTF-8 BOM and some do not; assuming
by extension leaves \ufeff glued to the first column name.
"""
import argparse
import codecs
import hashlib
import io
import json
import pathlib
import zipfile

SNAP = pathlib.Path("/snap/2026-10-07-bootstrap")
WORK = pathlib.Path("/work")

# ------------------------------------------------------------------ encoding policy
# utf-16/utf-8 BOMs are detected from bytes; everything else is a candidate list.
# latin-1 is deliberately NOT a candidate: it never fails, so it can never discriminate.
ENCODING_CANDIDATES = ("utf-8", "gb18030", "cp1251")

# Files whose metadata encoding is wrong, with the evidence for the override.
ENCODING_OVERRIDE = {
    # tabular/object-mapping.json says encoding_strict_ok="latin-1". That is the
    # fallback result (latin-1 accepts any byte). Decoded as cp1251 the high bytes form
    # 7348 Cyrillic characters -- exactly the number of high bytes -- and rows pair a
    # Cyrillic transliteration with its Latin twin, e.g.
    #   53,53,Mан-дон-зар-па,,Lon-don-zar-pa   and   34,34,без имени,,no name
    # koi8-r / iso8859-5 give mojibake at the same offsets.
    "tib19pdb_orig.txt": "cp1251",
}


def esc(s):
    """Escape what would otherwise break the line-oriented TSV. Backslash FIRST."""
    return (s.replace("\\", "\\\\").replace("\t", "\\t")
             .replace("\n", "\\n").replace("\r", "\\r"))


def resolve(chain):
    """Resolve '<outer.zip>!<path>' against the versioned snapshot, descending zips.

    roots.yaml forbids mounting the authoritative source: the import view is the
    versioned snapshot. The '!' separators are not 1:1 with archive nesting, so at each
    hop we take the longest entry prefix that opens as a zip and recurse.
    """
    segs = chain.split("!")
    blob = (SNAP / segs[0]).read_bytes()
    target = "/".join(segs[1:]) if len(segs) > 1 else None
    if target is None:
        return blob

    def find(zf, path):
        if path in zf.namelist():
            return zf.read(path)
        parts = path.split("/")
        for i in range(len(parts), 0, -1):
            pre = "/".join(parts[:i])
            if pre in zf.namelist():
                data = zf.read(pre)
                rest = "/".join(parts[i:])
                try:
                    inner = zipfile.ZipFile(io.BytesIO(data))
                except zipfile.BadZipFile:
                    if rest:
                        continue
                    return data
                return find(inner, rest) if rest else data
        raise KeyError("member not found: %r" % path)

    return find(zipfile.ZipFile(io.BytesIO(blob)), target)


def decode(body, name):
    """Return (text, encoding, bom). Decided from bytes; override where metadata lies."""
    bom = None
    if body[:3] == b"\xef\xbb\xbf":
        bom, body = "utf-8", body[3:]
    elif body[:2] in (b"\xff\xfe", b"\xfe\xff"):
        bom, body = "utf-16", body[2:]
    if bom == "utf-16":
        return body.decode("utf-16"), "utf-16", bom
    if name in ENCODING_OVERRIDE:
        enc = ENCODING_OVERRIDE[name]
        return body.decode(enc), enc, bom
    for enc in ENCODING_CANDIDATES:
        try:
            return body.decode(enc), enc, bom
        except UnicodeDecodeError:
            continue
    raise SystemExit("undecodable: %s" % name)


def sniff_delimiter(text, hint):
    """Delimiter from the bytes, not from metadata; hint only breaks a genuine tie."""
    head = text.split("\n")[:300]
    tabs = sum(l.count("\t") for l in head)
    commas = sum(l.count(",") for l in head)
    if tabs > commas:
        return "\t"
    if commas > tabs:
        return ","
    if hint in ("\t", ","):
        return hint
    raise SystemExit("delimiter undetermined")


def parse_text(text, delim):
    """Split into rows with the csv module so quotes are honoured."""
    import csv
    rows = list(csv.reader(io.StringIO(text, newline=""), delimiter=delim,
                           quotechar='"', doublequote=True))
    rows = [r for r in rows if r]           # drop pure blank lines
    return rows


def infer_type(values):
    """Column type from the data: bigint when EVERY non-empty value is an integer."""
    seen = False
    for v in values:
        if v is None or v == "":
            continue
        seen = True
        s = v.strip()
        try:
            int(s)
        except ValueError:
            return "text"
    return "bigint" if seen else "text"


def build_one(o):
    name = o["chain"].split("!")[-1].split("/")[-1]
    raw = resolve(o["chain"])
    sha = hashlib.sha256(raw).hexdigest()
    text, enc, bom = decode(raw, name)
    delim = sniff_delimiter(text, (o.get("dlg") or {}).get("delimiter"))
    rows = parse_text(text, delim)
    if not rows:
        raise SystemExit("%s: no rows after parse" % name)
    header = rows[0]
    body = rows[1:]
    # Ragged rows are a real property of some sources, not automatically a parse bug.
    # nima_feat_desig.txt has two blocks: 626 rows of 3 fields (Feat_Code/Feat_Class/
    # Feat_Name) and 16 rows of 8 that express "X is a subtype of Y", e.g.
    #   PPLA,H,CAPITIAL_OF,A,FIRST-ORDER_ADMINISTRATIVE_DIVISION,,,
    # It even embeds TABs inside an attribute name:
    #   PPLC,P,CAPITIAL_OF,A,COUNTRY_(PCLD\t_PCLF\t_PCLI\t_PCLS)
    # Widening to the max width and padding with '' preserves every field; the row-width
    # variation is recorded in the contract and raised in the ruling list rather than
    # being silently truncated or aborting the batch.
    widths = sorted({len(r) for r in rows})
    ncol = widths[-1]
    ragged = len(widths) > 1
    if ncol != len(header):
        # header is narrower than the data: extend names so no column is unnamed
        header = list(header) + ["c%d_extra" % (i + len(header))
                                 for i in range(ncol - len(header))]
    pad = 0
    for i, r in enumerate(body):
        if len(r) != ncol:
            pad += 1
            body[i] = list(r) + [""] * (ncol - len(r))
    cols = []
    for i in range(ncol):
        vals = [r[i] for r in body]
        cols.append({
            "ordinal": i,
            "target_column": "c%d_%s" % (i, _slug(header[i]) or "col"),
            "source_name": header[i],
            "pg_type": infer_type(vals),
            "nullable": True,          # tabular sources declare no NOT NULL
        })
    # Payload is what COPY reads. COPY text format has exactly one NULL spelling: a
    # field that is precisely \N. An empty field is the empty string.
    #
    # CSV/TSV carriers have no NULL marker at all, so an empty field there is
    # indistinguishable from a missing one. We map empty -> NULL, and record the policy
    # in the contract so readback can assert it rather than assume it. A literal
    # two-character "\N" arriving from the source would otherwise be eaten as NULL, so
    # esc() doubles the backslash (that is why backslash is escaped first).
    empty_value = "NULL"
    lines = []
    for r in body:
        lines.append("\t".join("\\N" if v == "" else esc(v) for v in r))
    payload = ("\n".join(lines) + "\n").encode("utf-8") if lines else b""
    return {
        "source_object_id": o["oid"],
        "source_chain": o["chain"],
        "source_sha256": sha,
        "source_bytes": len(raw),
        "encoding": enc,
        "bom": bom,
        "delimiter": delim,
        "target_schema": "harv",
        "target_table": _slug(name) or "t",
        "columns": cols,
        "row_count": len(body),
        "row_widths_observed": widths,
        "ragged_rows_padded": pad,
        "empty_value_policy": empty_value,
        "payload_sha256": hashlib.sha256(payload).hexdigest(),
        "payload_bytes": len(payload),
        "_payload": payload,
    }


def _slug(s):
    out = []
    for ch in s.strip():
        if ch.isalnum() and ch.isascii():
            out.append(ch.lower())
        elif ch in " -_./":
            out.append("_")
    return "".join(out).strip("_")[:48]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--emit-contract", action="store_true")
    args = ap.parse_args()
    spec = json.loads((WORK / "batch-spec.json").read_bytes())
    out = WORK / "artifacts"
    out.mkdir(parents=True, exist_ok=True)
    contract = {}
    for o in spec["objects"]:
        e = build_one(o)
        payload = e.pop("_payload")
        (out / ("%s.payload.tsv" % e["target_table"])).write_bytes(payload)
        contract[e["target_table"]] = e
        print("%-46s %-8s %-2s rows=%-7d cols=%-3d payload=%d" % (
            e["target_table"][:46], e["encoding"], repr(e["delimiter"]),
            e["row_count"], len(e["columns"]), e["payload_bytes"]))
    doc = {"batch": "tabular-17", "objects": contract}
    blob = json.dumps(doc, ensure_ascii=False, sort_keys=True, indent=1).encode("utf-8")
    (out / "contract-tabular-17.json").write_bytes(blob)
    print("\nCONTRACT_SHA = %s" % hashlib.sha256(blob).hexdigest())
    print("CONTRACT_BYTES = %d" % len(blob))


if __name__ == "__main__":
    main()