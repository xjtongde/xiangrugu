#!/usr/bin/env python3
"""Build contract + payloads for ten CBDB dictionary tables (batch 1329 rows).

PATH DISCIPLINE: every path here derives from ONE constant pair. HOST_ROOT is the
host-32 artifacts root; OUT is derived from it and never retyped elsewhere.
(Previous boxes: five incidents of hand-writing the same path in a second place.)
"""
import hashlib, json, pathlib, sqlite3, sys

sys.path.insert(0, "/app/datamgmt/src")
from xiangrugu_datamgmt.unordered_values import (
    UnorderedSchema, UnorderedColumn, UnorderedLimits, header_bytes, trailer_bytes,
    encode_unordered_row)

# ── single source of truth for paths ───────────────────────────────────────────
BATCH = "dict10-1329"
HOST_ROOT = pathlib.Path("/opt/mydocker/xiangrugu/data/var/b-batch")   # host 32 view
OUT = HOST_ROOT / BATCH                                                # artifacts dir
MAP = pathlib.Path("/tmp/map1329.json")                                # mapping copy
SRC = pathlib.Path("/src/harvard/cbdb/cbdb_20260919.sqlite3")          # in build container
MAPPING_SHA = "297b7c766baa40cc660f262e1ac433973d5d8bdde8c28eb2aca90733bfaec7d9"

TABLES = ["OFFICE_CATEGORIES", "POSSESSION_DATA", "POSSESSION_ADDR", "DYNASTIES", "APPOINTMENT_CODE_TYPE_REL", "TEXT_TYPE", "TEXT_BIBLCAT_CODE_TYPE_REL", "KIN_MOURNING_STEPS", "ENTRY_CODE_TYPE_REL", "STATUS_CODE_TYPE_REL"]
ADJUDICATED = {
    "OFFICE_CATEGORIES": "736bd6642674c89d664f9935df65aea1bcb4f5ddb7abb6bf3c089b63ffe00c56",
    "POSSESSION_DATA": "88d57e94cb429eaaffb5b3e8c522453fe52dcfd5d560ad9b6ecc9754b353516e",
    "POSSESSION_ADDR": "1d5a5b33a9b34e09b3e901c5be0f1f4d5f6310ecb5a5e2d02b9abbc2b1ad30eb",
    "DYNASTIES": "3e86b919edc9461e893cce8c1382145a33f2640fd428687fb1e541279059d3b1",
    "APPOINTMENT_CODE_TYPE_REL": "f93099bd7e7e19a139f362727d0cf8a42f35acc17e88f4bbae49cba7fcf6a29a",
    "TEXT_TYPE": "db4e29cd9a3f096f6720c183480102e7d3ffe300d0fcf02d52fdb615274cead3",
    "TEXT_BIBLCAT_CODE_TYPE_REL": "d3cd244505d287fd9a263a2afaf6f3238625fcbe84260b658c9302b70adfa24b",
    "KIN_MOURNING_STEPS": "58b9b54cd0064f2b5f14cb0ef619e85b976199b9aa6020c976eca63372976734",
    "ENTRY_CODE_TYPE_REL": "89770e2e4a837509559f71b5ba6514ff3e2154c080ca9152c34eb92b660bec99",
    "STATUS_CODE_TYPE_REL": "86aea2e03e4766399097f2e1d76cd693b4a19291c4246fd802bbce8d8ffd6090"
}
EXPECT_ROWS = {
    "OFFICE_CATEGORIES": 15,
    "POSSESSION_DATA": 60,
    "POSSESSION_ADDR": 62,
    "DYNASTIES": 85,
    "APPOINTMENT_CODE_TYPE_REL": 109,
    "TEXT_TYPE": 126,
    "TEXT_BIBLCAT_CODE_TYPE_REL": 144,
    "KIN_MOURNING_STEPS": 159,
    "ENTRY_CODE_TYPE_REL": 284,
    "STATUS_CODE_TYPE_REL": 285
}


def canon(sch, rows, n):
    lim = UnorderedLimits()
    h = hashlib.sha256()
    h.update(header_bytes(sch))
    for f in sorted(encode_unordered_row(sch, tuple(r), limits=lim) for r in rows):
        h.update(f)
    h.update(trailer_bytes(n))
    return h.hexdigest()


def load_mapping():
    """Read the mapping ONCE, verify its raw-byte digest, then parse THAT SAME buffer.

    The hash input and the json.loads input are the same object (`raw`). Re-opening
    the file would let the verified bytes and the parsed bytes diverge. Hashing
    json.dumps(mp) instead would be worse: a trailing newline changes the raw sha256
    while the parsed object stays equal, so a tampered copy would pass.
    Exits non-zero BEFORE any output directory is created.
    """
    raw = MAP.read_bytes()
    actual = hashlib.sha256(raw).hexdigest()
    if actual != MAPPING_SHA:
        print("MAPPING_SHA_MISMATCH expected=%s actual=%s" % (MAPPING_SHA, actual))
        sys.exit(2)
    return json.loads(raw)


def esc(s):
    """Escape the bytes that would otherwise break the line-oriented TSV.

    The backslash must be escaped FIRST and by itself: COPY text format treats it as
    its own escape character, so a value ending in a literal backslash would swallow
    the following TAB and be read as a shorter row (ALTNAME_DATA rowid 114308).
    """
    return (s.replace("\\", "\\\\").replace("\t", "\\t")
             .replace("\n", "\\n").replace("\r", "\\r"))


def main():
    mp = load_mapping()
    ents = {}
    def walk(o):
        if isinstance(o, dict):
            if o.get('source_object_name') in TABLES:
                ents.setdefault(o['source_object_name'], o)
            for v in o.values(): walk(v)
        elif isinstance(o, list):
            for v in o: walk(v)
    walk(mp)
    assert set(ents) == set(TABLES), "mapping missing: %s" % sorted(set(TABLES) - set(ents))

    con = sqlite3.connect("file:%s?mode=ro&immutable=1" % SRC, uri=True)
    OUT.mkdir(parents=True, exist_ok=True)
    contract = {}
    for t in TABLES:
        e = ents[t]
        cols = sorted(e['columns'], key=lambda c: c['source_ordinal'])
        pragma = con.execute('PRAGMA table_info("%s")' % t).fetchall()
        # per-column nullability / pk / ordinal taken FROM SOURCE, not from a template
        for i, c in enumerate(cols):
            s = [r for r in pragma if r[1] == c['source_name']][0]
            assert bool(s[3]) == (not c['target_nullable_candidate']), \
                "%s.%s nullability drift src=%s map=%s" % (t, c['source_name'], s[3], c['target_nullable_candidate'])
            # PK membership AND position must agree with source. Comparing only
            # `pk_ordinal == 1` would wrongly demand a single-column PK: in composite
            # tables PRAGMA gives pk positions 1..N while non-PK columns report 0.
            assert (s[5] or None) == (c['source_pk_ordinal'] or None), \
                "%s.%s pk drift src_pos=%s map_ord=%s" % (t, c['source_name'], s[5], c['source_pk_ordinal'])
            assert s[0] == c['source_ordinal'], "%s.%s ordinal drift" % (t, c['source_name'])
        names = [c['source_name'] for c in cols]
        rows = con.execute('select %s from "%s" order by %s' % (
            ", ".join('"%s"' % n for n in names), t, '"%s"' % names[0])).fetchall()
        n = len(rows)
        assert n == EXPECT_ROWS[t], "%s rows %d != expected %d" % (t, n, EXPECT_ROWS[t])
        sch = UnorderedSchema(source_object_id=e['source_object_id'], columns=tuple(
            UnorderedColumn(source_ordinal=i, column_key=c['column_identity'],
                            pg_type=c['approved_type'],
                            allow_null_value=c['target_nullable_candidate'])
            for i, c in enumerate(cols)))
        # DIGEST uses raw sqlite values so bigint columns stay int -- encode_unordered_row
        # raises unsupported_type on a str for pg_type="bigint". The TSV below is the only
        # place values are stringified. (Prior builders did exactly this; I regressed it.)
        digest = canon(sch, [tuple(r) for r in rows], n)
        assert digest == ADJUDICATED[t], "%s: digest drifted %s != %s" % (t, digest, ADJUDICATED[t])
        lines = []
        for r in rows:
            cells = []
            for v in r:
                if v is None: cells.append("\\N")
                elif isinstance(v, bool): cells.append("1" if v else "0")
                else:
                    s = str(v)
                    # TAB/CR/LF are escaped so the line-oriented payload cannot be
                    # broken by a control character inside a value; a value that is
                    # literally backslash+N must not be read back as NULL.
                    cells.append("\\\\N" if s == "\\N" else esc(s))
            lines.append("\t".join(cells))
        payload = (("\n".join(lines) + "\n").encode("utf-8") if lines else b"")
        (OUT / ("%s.payload.tsv" % t)).write_bytes(payload)
        # 🔴 composite PK ORDER comes from source_pk_ordinal, NOT column position.
        # In this batch POSSESSION_ADDR and APPOINTMENT_CODE_TYPE_REL have their PK
        # order REVERSED relative to column order; taking the first N columns would be wrong.
        pkcols = sorted([c for c in cols if c.get('source_pk_ordinal')],
                        key=lambda c: c['source_pk_ordinal'])
        pk = [c['target_name_candidate'] for c in pkcols]
        contract[t] = {
            "source_object_id": e['source_object_id'],
            "target_schema": e['target_schema_candidate'],
            "target_table": e['target_table_candidate'],
            "expected_rows": n,
            "source_canonical_sha256": digest,
            "payload_sha256": hashlib.sha256(payload).hexdigest(),
            "primary_key": {"columns_in_order": pk},
            "columns": [{"target_column": c['target_name_candidate'],
                         "source_name": c['source_name'],
                         "column_identity": c['column_identity'],
                         "pg_type": c['approved_type'],
                         "nullable": c['target_nullable_candidate'],
                         "source_notnull": bool([r for r in pragma if r[1] == c['source_name']][0][3])}
                        for c in cols]}
        print("%-24s rows=%-4d payload_sha=%s… pk=%s" % (
            t, n, contract[t]["payload_sha256"][:16], pk))
    (OUT / "contract-ten-tables.json").write_text(json.dumps(
        {"version": 1, "release_id": "2026-11-29-dict10-1329",
         "batch_dir": BATCH, "out_dir_on_host": str(OUT),
         "mapping_contract_sha256": MAPPING_SHA,
         "total_expected_rows": sum(EXPECT_ROWS.values()),
         "tables": contract}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("contract written; total rows =", sum(EXPECT_ROWS.values()))


main()
