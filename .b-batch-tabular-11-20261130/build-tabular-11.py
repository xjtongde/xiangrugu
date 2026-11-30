#!/usr/bin/env python3
"""Build the 11-object tabular batch against AUTHORITATIVE names and columns.

This is the correction of .b-batch-tabular-17-20261130: that box invented its own
table names (_slug of the source filename) and its own column names (c<N>_<slug>),
and never read naming-draft.json or object-mapping.json. Both are read here, with
mandatory read-back printing so "what was read" and "what is used" can be compared.

Authoritative sources
  naming-draft.json  draft_entries[].candidate_table_name_draft  -> target table
                     draft_entries[].schema_draft                -> target schema
                     retained[].existing_name (split '.')        -> ALREADY IN PRODUCTION
  object-mapping.json proposed_objects[].fields[]                -> columns
                     fields[].target_name / source_column_ordinal / target_type /
                     null_policy

Behaviours this batch DELIBERATELY REVERSES from the previous box
  * no bigint inference: every authoritative target_type here is 'text', even where a
    column holds only digits. Values stay strings, so '007' keeps its leading zeros.
  * no empty->NULL: null_policy is 'empty_string=preserve_not_null', so an empty field
    is written as the EMPTY STRING, never as \\N.

Retained from the cbdb chain
  * esc() escapes BACKSLASH FIRST, then TAB/CR/LF (COPY text format treats backslash as
    its own escape character; a trailing literal backslash would swallow the next TAB).
  * encoding is decided from BYTES. latin-1 decodes everything, so a successful latin-1
    decode proves nothing; tib19pdb_orig.txt is cp1251 by semantic evidence.
  * BOM is stripped per file, decided from the first bytes, never assumed by extension.

Source-completeness guard (the gap that let the previous box lose a row)
  The previous batch treated physical line 0 as a header unconditionally. For
  china_chron.txt the authority records "headerless_first_line_is_data": true and the
  bytes agree: line 0 is 秦/庄襄王/-249 BCE and the last column runs 1.00..677.00 with
  677 distinct values. So a header is only stripped when the source actually has one,
  and the guard asserts physical_lines - header ?  == rows.
"""
import argparse
import csv
import hashlib
import io
import json
import pathlib
import sys
import zipfile

SNAP = pathlib.Path("/snap/2026-10-07-bootstrap")
WORK = pathlib.Path("/work")
PKG = pathlib.Path("/pkg")

# encoding decided from bytes; latin-1 is NOT a candidate (it never fails, so it can
# never discriminate). Overrides carry their own justification.
ENCODING_CANDIDATES = ("utf-8", "gb18030", "cp1251")
ENCODING_OVERRIDE = {
    # object-mapping.json says "latin-1"; that is the fallback result, not a finding.
    # Decoded as cp1251 all 7348 high bytes become Cyrillic and pair with the adjacent
    # Latin field (без имени / no name, Ман-дон-зар-па / Lon-don-zar-pa).
    "tib19pdb_orig.txt": "cp1251",
}


def esc(s):
    """Backslash FIRST: COPY text format treats it as its own escape character."""
    return (s.replace("\\", "\\\\").replace("\t", "\\t")
             .replace("\n", "\\n").replace("\r", "\\r"))


def resolve(chain):
    """Resolve '<outer.zip>!<member>' against the read-only snapshot, descending zips."""
    segs = chain.split("!")
    blob = (SNAP / segs[0]).read_bytes()
    if len(segs) == 1:
        return blob
    target = "/".join(segs[1:])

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
    bom = None
    if body[:3] == b"\xef\xbb\xbf":
        bom, body = "utf-8", body[3:]
    elif body[:2] in (b"\xff\xfe", b"\xfe\xff"):
        bom, body = "utf-16", body[2:]
    if bom == "utf-16":
        return body.decode("utf-16"), "utf-16", bom
    if name in ENCODING_OVERRIDE:
        return body.decode(ENCODING_OVERRIDE[name]), ENCODING_OVERRIDE[name], bom
    for enc in ENCODING_CANDIDATES:
        try:
            return body.decode(enc), enc, bom
        except UnicodeDecodeError:
            continue
    raise SystemExit("undecodable: %s" % name)


def sniff_delimiter(text, hint):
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


def load_authority():
    nd = json.loads((PKG / "rollup/naming-draft.json").read_bytes())
    om = json.loads((PKG / "tabular/object-mapping.json").read_bytes())["proposed_objects"]
    draft, retained = {}, {}
    for e in nd["draft_entries"]:
        sid = e["object_ref"]["source_object_id"]
        draft[sid] = {"table": e["candidate_table_name_draft"],
                      "schema": e["schema_draft"],
                      "status": e["status"], "lane": e.get("lane")}
    for e in nd["retained"]:
        sid = e["object_ref"]["source_object_id"]
        if sid in draft:
            continue
        sch, nm = e["existing_name"].split(".", 1)
        retained[sid] = {"table": nm, "schema": sch, "status": e["action"],
                         "existing_name": e["existing_name"]}
    return draft, retained, {o["source_object_id"]: o for o in om}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", default="batch-spec.json")
    args = ap.parse_args()
    draft, retained, ommap = load_authority()
    spec = json.loads((WORK / args.spec).read_bytes())
    out = WORK / "artifacts"
    out.mkdir(parents=True, exist_ok=True)
    contract = {}
    report = []
    for o in spec["objects"]:
        sid = o["oid"]
        if sid in retained:
            raise SystemExit("refusing to build retained object (already in production): %s"
                             % retained[sid]["existing_name"])
        if sid not in draft:
            raise SystemExit("no authoritative draft name for %s" % sid)
        a = draft[sid]
        table, schema = a["table"], a["schema"]
        if not table or len(table) > 63:
            raise SystemExit("name missing or over 63 chars: %r (%d)" % (table, len(table or "")))
        if sid not in ommap:
            raise SystemExit("no object-mapping entry for %s" % sid)
        m = ommap[sid]
        chain = m["source_file_or_chain"]
        name = chain.split("!")[-1].split("/")[-1]
        raw = resolve(chain)
        sha = hashlib.sha256(raw).hexdigest()
        text, enc, bom = decode(raw, name)
        delim = sniff_delimiter(text, (m.get("dialect_observations") or {}).get("delimiter"))

        # GUARD 1 - count source records from the BYTES on a path independent of the
        # parser. The parser below can be wrong; a byte count cannot lie about how many
        # record separators the file holds. Only a trailing separator is discounted.
        # This is the check the previous box lacked: it had payload_bytes/row_count, but
        # both were derived from its own parse, so nothing independently counted the
        # source. (That is a builder defect, not a gap in the four-item readback, which
        # only ever verifies payload <-> database.)
        # Count on the DECODED text, not on raw bytes: in UTF-16LE a newline is 0a 00,
        # so raw.count(b"\n") happens to match but raw.endswith(b"\n") is false whenever
        # the file ends with a CRLF, adding a phantom record. Counting characters in the
        # already-decoded text keeps the count independent of the CSV parser while being
        # correct for every encoding we carry.
        src_records = text.count("\n")
        if not text.endswith("\n"):
            src_records += 1
        phys = text.split("\n")
        if phys and phys[-1] == "":
            phys = phys[:-1]
        nonempty = [l for l in phys if l.strip()]
        if len(nonempty) != src_records:
            raise SystemExit("%s: byte-counted records %d != non-empty lines %d"
                             % (name, src_records, len(nonempty)))

        flags = m.get("structural_flags") or {}
        headerless = bool(flags.get("headerless_first_line_is_data"))
        rows = [r for r in csv.reader(io.StringIO("\n".join(nonempty), newline=""),
                                      delimiter=delim, quotechar='"', doublequote=True) if r]
        # GUARD 2 - a headerless source has ZERO header lines, so line 0 is data.
        n_header = 0 if headerless else 1
        body = rows[n_header:]

        fields = sorted(m["fields"], key=lambda f: f["source_column_ordinal"])
        ords = [f["source_column_ordinal"] for f in fields]
        if ords != list(range(1, len(ords) + 1)):
            raise SystemExit("%s: field ordinals not 1..N contiguous: %s" % (table, ords))
        ncol = len(fields)
        if body and len(body[0]) != ncol:
            raise SystemExit("%s: data has %d fields, authority declares %d"
                             % (table, len(body[0]), ncol))
        widths = sorted({len(r) for r in rows})
        if len(widths) > 1:
            raise SystemExit("%s: ragged rows %s -- needs a ruling, not a silent pad"
                             % (table, widths))

        # GUARD 3 - loaded rows must equal byte-counted records minus header lines.
        if len(body) != src_records - n_header:
            raise SystemExit("%s: %d records - %d header != %d rows"
                             % (table, src_records, n_header, len(body)))
        # Disagreement with the authority is recorded, not aborting: china_chron.txt is
        # known to disagree (authority 676, bytes 677) and is a ruling item, not a stop.
        obs = (m.get("worksheets_observed") or [{}])[0].get("data_records_observed")
        obs_match = (obs == len(body))

        cols = [{"ordinal": i, "target_column": f["target_name"],
                 "source_name": f.get("original_name"),
                 "pg_type": f["target_type"], "null_policy": f["null_policy"],
                 "nullable": f["nullable"]} for i, f in enumerate(fields)]
        # empty string stays empty string: never \N. All columns are text by authority.
        lines = ["\t".join(esc(v) for v in r) for r in body]
        payload = ("\n".join(lines) + "\n").encode("utf-8") if lines else b""

        contract[table] = {
            "source_object_id": sid,
            "source_chain": chain,
            "source_sha256": sha,
            "source_bytes": len(raw),
            "encoding": enc,
            "bom": bom,
            "delimiter": delim,
            "headerless_first_line_is_data": headerless,
            "source_records_from_bytes": src_records,
            "header_lines": n_header,
            "authority_data_records_observed": obs,
            "row_count": len(body),
            "target_schema": schema,
            "target_table": table,
            "authoritative_status": a["status"],
            "columns": cols,
            "empty_value_policy": "preserve_not_null",
            "type_inference": False,
            "payload_sha256": hashlib.sha256(payload).hexdigest(),
            "payload_bytes": len(payload),
        }
        (out / ("%s.payload.tsv" % table)).write_bytes(payload)
        report.append((table, schema, len(body), enc, ncol, headerless, obs, obs_match,
                       len(payload), src_records))

    print("%-54s %-5s %-7s %-7s %-8s %-4s %-7s %-8s %s" % (
        "AUTHORITATIVE TABLE NAME", "SCH", "SRC_REC", "ROWS", "ENC", "COL", "HDRLESS",
        "AUTH_OBS", "PAYLOAD"))
    print("-" * 124)
    for t, s, n, e, c, h, obs, m, pb, sr in report:
        print("%-54s %-5s %-7d %-7d %-8s %-4d %-7s %-8s %d%s" % (
            t, s, sr, n, e, c, h, obs, pb,
            "" if m else "  <-- AUTHORITY_DIFF(ruling)"))
    doc = {"batch": "tabular-11-authoritative", "objects": contract}
    blob = json.dumps(doc, ensure_ascii=False, sort_keys=True, indent=1).encode("utf-8")
    (out / "contract-tabular-11.json").write_bytes(blob)
    print("\nTABLES=%d  TOTAL_ROWS=%d" % (len(contract), sum(r[2] for r in report)))
    print("CONTRACT_SHA = %s" % hashlib.sha256(blob).hexdigest())
    print("CONTRACT_BYTES = %d" % len(blob))


if __name__ == "__main__":
    main()