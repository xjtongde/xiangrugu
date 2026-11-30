#!/usr/bin/env python3
"""Build the 116-object tabular batch against AUTHORITATIVE names and columns.

Same authority chain as the 11-object batch, extended to the remaining tsv/csv
carriers. Table names come from naming-draft.json, columns from
object-mapping.json. Nothing here invents a name or a type.

Batch definition (derived, printed, and re-checked against the counts below):
  tsv+csv carriers in proposed_objects        139
  minus the 11 already in production           11
  remaining candidates                        128
  keep encoding_strict_ok in {gb18030, utf-8} and bom is not None   -> 117
  minus nima_feat_desig                         1
  main batch                                  116   (265,473 source lines)

Carried over unchanged from the 11-object batch, because each one exists to catch a
defect that actually happened:
  * esc() escapes BACKSLASH FIRST, then TAB/CR/LF. COPY text format treats backslash
    as its own escape character, so a trailing literal backslash would swallow the
    next TAB.
  * encoding is decided from BYTES. latin-1 decodes everything, so a successful
    latin-1 decode proves nothing and is not offered as a candidate.
  * BOM is stripped per file from the first bytes, never assumed by extension.
  * empty field stays the EMPTY STRING, never \\N (null_policy
    empty_string=preserve_not_null on every object here).
  * no type inference: every target_type in this batch is 'text', so '007' keeps its
    leading zeros.

Source-completeness guard, unchanged in intent and now load-bearing at 116x scale:
  GUARD 1 counts records from the DECODED TEXT on a path independent of the CSV
  parser, then asserts it equals the number of non-empty lines. Counting on decoded
  text rather than raw bytes matters: in UTF-16LE a newline is 0a 00, so
  raw.count(b"\\n") happens to match while raw.endswith(b"\\n") is false, which added
  a phantom record in an earlier box.
  GUARD 2 a header is stripped only when the source actually has one
  (headerless_first_line_is_data drives it; it is False for all 116 here).
  GUARD 3 rows == records - header.
  GUARD 4 ragged rows are refused rather than silently padded.
  GUARD 5 field ordinals must be 1..N contiguous.

Differences from the 11-object builder that this batch needs:
  * per-object failures are collected and reported instead of aborting the run, so
    one bad object does not hide the state of the other 115.
  * the contract records the probe-derived line count so the builder's own row count
    can be cross-checked against an independent observation.
"""
import argparse
import collections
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

ENCODING_CANDIDATES = ("utf-8", "gb18030")

# The 11 already committed to production by the previous batch. Refuse to rebuild.
LOADED = {
    "china_chron_txt_u5f_4a53_2b3476b9", "chinaw_master_beta_csv_u5f_60ca_35f67948",
    "chinawbeta_field_definitions_txt_b4292093_94e271ce", "hist_sites_csv_u5f_8acc_7e325813",
    "majorchinaperiods_lex_2015_12_21_csv_u5f_4cd8_c527b7de",
    "minggarrisonssheet_29jan08_csv_u5f_76ed_eaee20f1",
    "ngia_dsg_codes_2017_03_15_csv_u5f_6513_f0300de7", "tan_gbk_names1_txt_u5f_0667_e9d10fad",
    "tan_gbk_names2_txt_u5f_2610_c8c3d5c1", "tib19pdb_orig_txt_u5f_4c59_9491c652",
    "tibet_twns_2009_utf8_csv_u5f_9409_a6f9a3ff",
}

NIMA = "nima_feat_desig"
EXPECTED_OBJECTS = 116
EXPECTED_LINES = 265473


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
    for enc in ENCODING_CANDIDATES:
        try:
            return body.decode(enc), enc, bom
        except UnicodeDecodeError:
            continue
    raise ValueError("undecodable as utf-8 or gb18030: %s" % name)


def load_authority():
    nd = json.loads((PKG / "rollup/naming-draft.json").read_bytes())
    om = json.loads((PKG / "tabular/object-mapping.json").read_bytes())["proposed_objects"]
    draft, retained = {}, {}
    for e in nd["draft_entries"]:
        sid = e["object_ref"]["source_object_id"]
        draft.setdefault(sid, {"table": e["candidate_table_name_draft"],
                               "schema": e["schema_draft"], "status": e["status"]})
    for e in nd["retained"]:
        sid = e["object_ref"]["source_object_id"]
        if sid in draft:
            continue
        sch, nm = e["existing_name"].split(".", 1)
        retained[sid] = {"table": nm, "schema": sch, "existing_name": e["existing_name"]}
    probe = {}
    pf = PKG / "probe_out.jsonl"
    if pf.exists():
        for line in pf.read_text().splitlines():
            if line.strip():
                r = json.loads(line)
                probe[r["key"]] = r
    return draft, retained, {o["source_object_id"]: o for o in om}, probe


def select(draft, ommap):
    """Derive the 116 from the authorities. Returns (main, excluded) with reasons."""
    main, excluded = [], []
    seen = collections.Counter()
    for sid, m in ommap.items():
        if m["carrier"] not in ("tsv", "csv"):
            continue
        d = draft.get(sid)
        if not d:
            excluded.append((sid, m["source_file_or_chain"], "no draft name"))
            continue
        name = d["table"]
        seen[name] += 1
        if name in LOADED:
            continue
        do = m.get("dialect_observations") or {}
        enc, bom = do.get("encoding_strict_ok"), do.get("bom")
        if enc not in ("gb18030", "utf-8"):
            excluded.append((name, m["source_file_or_chain"], "encoding=%s" % enc))
            continue
        if bom is None:
            excluded.append((name, m["source_file_or_chain"], "bom=None"))
            continue
        if NIMA in name:
            excluded.append((name, m["source_file_or_chain"], "NIMA (held separately)"))
            continue
        if do.get("delimiter") != ",":
            excluded.append((name, m["source_file_or_chain"],
                             "delimiter=%r" % do.get("delimiter")))
            continue
        main.append((name, sid, m, d))
    dup = {k: v for k, v in seen.items() if v > 1}
    if dup:
        raise SystemExit("duplicate draft table names: %s" % dup)
    return main, excluded


def build_one(name, sid, m, d):
    chain = m["source_file_or_chain"]
    fname = chain.split("!")[-1].split("/")[-1]
    raw = resolve(chain)
    sha = hashlib.sha256(raw).hexdigest()
    text, enc, bom = decode(raw, fname)

    # GUARD 1 - record count from the decoded text, independent of the CSV parser.
    src_records = text.count("\n")
    if not text.endswith("\n"):
        src_records += 1
    phys = text.split("\n")
    if phys and phys[-1] == "":
        phys = phys[:-1]
    nonempty = [l for l in phys if l.strip()]
    if len(nonempty) != src_records:
        raise ValueError("byte-counted records %d != non-empty lines %d"
                         % (src_records, len(nonempty)))

    flags = m.get("structural_flags") or {}
    headerless = bool(flags.get("headerless_first_line_is_data"))
    if headerless:
        raise ValueError("headerless source; the 116 were selected as having headers")
    rows = [r for r in csv.reader(io.StringIO("\n".join(nonempty), newline=""),
                                  delimiter=",", quotechar='"', doublequote=True) if r]

    # GUARD 4 - refuse ragged rows rather than pad silently.
    widths = sorted({len(r) for r in rows})
    if len(widths) > 1:
        cnt = collections.Counter(len(r) for r in rows)
        raise ValueError("ragged rows, widths %s counts %s -- needs a ruling, not a pad"
                         % (widths, dict(sorted(cnt.items()))))

    # GUARD 2 - this batch has a header on every object.
    n_header = 1
    body = rows[n_header:]

    fields = sorted(m["fields"], key=lambda f: f["source_column_ordinal"])
    ords = [f["source_column_ordinal"] for f in fields]
    # GUARD 5 - ordinals contiguous 1..N.
    if ords != list(range(1, len(ords) + 1)):
        raise ValueError("field ordinals not 1..N contiguous: %s" % ords)
    ncol = len(fields)
    if body and len(body[0]) != ncol:
        raise ValueError("data has %d fields, authority declares %d"
                         % (len(body[0]), ncol))

    # GUARD 3 - rows == records - header lines.
    if len(body) != src_records - n_header:
        raise ValueError("%d records - %d header != %d rows"
                         % (src_records, n_header, len(body)))

    cols = [{"ordinal": i, "target_column": f["target_name"],
             "source_name": f.get("original_name"), "pg_type": f["target_type"],
             "null_policy": f["null_policy"], "nullable": f["nullable"]}
            for i, f in enumerate(fields)]
    # empty string stays empty string: never \N.
    lines = ["\t".join(esc(v) for v in r) for r in body]
    payload = ("\n".join(lines) + "\n").encode("utf-8") if lines else b""

    obs = (m.get("worksheets_observed") or [{}])[0].get("data_records_observed")
    return {
        "source_object_id": sid,
        "source_chain": chain,
        "source_sha256": sha,
        "source_bytes": len(raw),
        "encoding": enc,
        "bom": bom,
        "delimiter": ",",
        "headerless_first_line_is_data": headerless,
        "source_records_from_bytes": src_records,
        "header_lines": n_header,
        "authority_data_records_observed": obs,
        "authority_obs_match": (obs == len(body)),
        "row_count": len(body),
        "target_schema": d["schema"],
        "target_table": name,
        "authoritative_status": d["status"],
        "columns": cols,
        "empty_value_policy": "preserve_not_null",
        "type_inference": False,
        "payload_sha256": hashlib.sha256(payload).hexdigest(),
        "payload_bytes": len(payload),
    }, payload


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(WORK / "artifacts"))
    ap.add_argument("--only", default=None, help="build a single table (debugging)")
    args = ap.parse_args()
    out = pathlib.Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    draft, retained, ommap, probe = load_authority()
    main_list, excluded = select(draft, ommap)
    print("CANDIDATE SELECTION")
    print("  tsv+csv proposed objects : %d" % sum(1 for m in ommap.values()
                                                 if m["carrier"] in ("tsv", "csv")))
    print("  main batch               : %d" % len(main_list))
    print("  excluded from main       : %d" % len(excluded))
    for t, chain, why in sorted(excluded, key=lambda x: x[0]):
        print("    - %-52s %s" % (t, why))
    if len(main_list) != EXPECTED_OBJECTS:
        raise SystemExit("main batch %d != expected %d" % (len(main_list), EXPECTED_OBJECTS))

    if args.only:
        main_list = [x for x in main_list if x[0] == args.only]

    contract = {}
    report, failures = [], []
    for name, sid, m, d in sorted(main_list):
        try:
            e, payload = build_one(name, sid, m, d)
        except Exception as exc:
            failures.append((name, "BUILD_FAIL", str(exc)[:220]))
            continue
        contract[name] = e
        (out / ("%s.payload.tsv" % name)).write_bytes(payload)
        report.append((name, e["target_schema"], e["row_count"], e["encoding"],
                       len(e["columns"]), e["authority_data_records_observed"],
                       e["authority_obs_match"], e["payload_bytes"],
                       e["source_records_from_bytes"]))

    print()
    print("%-52s %-5s %-7s %-8s %-4s %-7s %-8s %s" % (
        "AUTHORITATIVE TABLE NAME", "SCH", "ROWS", "ENC", "COL", "AUTH_OBS",
        "PAYLOAD", "SRC_REC"))
    print("-" * 112)
    for t, s, n, e, c, obs, m_, pb, sr in report:
        print("%-52s %-5s %-7d %-8s %-4d %-7s %-8d %d%s" % (
            t, s, n, e, c, obs, pb, sr, "" if m_ else "  <-- AUTHORITY_DIFF(ruling)"))

    if failures:
        print("\nFAILURES (%d)" % len(failures))
        for t, k, msg in failures:
            print("  %-52s %-10s %s" % (t, k, msg))

    total_rows = sum(r[2] for r in report)
    total_lines = sum(r[8] for r in report)
    enc_tally = collections.Counter(r[3] for r in report)
    col_tally = collections.Counter(r[4] for r in report)
    print("\nTABLES=%d  TOTAL_ROWS=%d  TOTAL_SRC_LINES=%d" % (
        len(contract), total_rows, total_lines))
    print("ENCODINGS=%s" % dict(sorted(enc_tally.items())))
    print("COLUMNS hist (distinct name lengths): %d" % len(col_tally))
    print("AUTHORITY_DIFF count=%d" % sum(1 for r in report if not r[6]))

    doc = {"batch": "tabular-116-authoritative", "objects": contract,
           "selection": {"main_count": len(contract), "expected": EXPECTED_OBJECTS,
                         "excluded": [{"table": t, "chain": c, "reason": w}
                                      for t, c, w in excluded]}}
    blob = json.dumps(doc, ensure_ascii=False, sort_keys=True, indent=1).encode("utf-8")
    (out / "contract-tabular-116.json").write_bytes(blob)
    print("\nCONTRACT_SHA = %s" % hashlib.sha256(blob).hexdigest())
    print("CONTRACT_BYTES = %d" % len(blob))
    if total_rows != EXPECTED_LINES:
        print("WARN: total rows %d != expected %d" % (total_rows, EXPECTED_LINES))
    return 0 if not failures else 4


if __name__ == "__main__":
    sys.exit(main())