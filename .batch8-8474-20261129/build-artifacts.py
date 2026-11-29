#!/usr/bin/env python3
"""Build contract + payloads for eight CBDB tables (batch 8474 rows).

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
BATCH = "batch8-8474"
HOST_ROOT = pathlib.Path("/opt/mydocker/xiangrugu/data/var/b-batch")   # host 32 view
OUT = HOST_ROOT / BATCH                                                # artifacts dir
MAP = pathlib.Path("/tmp/map8474.json")                                # mapping copy
SRC = pathlib.Path("/src/harvard/cbdb/cbdb_20260919.sqlite3")          # in build container
MAPPING_SHA = "297b7c766baa40cc660f262e1ac433973d5d8bdde8c28eb2aca90733bfaec7d9"

TABLES = ["EVENTS_DATA", "ASSOC_CODE_TYPE_REL", "KINSHIP_CODES", "ETHNICITY_TRIBE_CODES", "BIOG_INST_DATA", "NIAN_HAO", "SOCIAL_INSTITUTION_NAME_CODES", "OFFICE_TYPE_TREE"]
ADJUDICATED = {
    "EVENTS_DATA": "e0117e8e78c1d81536acbdffaa0e57ad97a848df138551029fed54e6aefa3165",
    "ASSOC_CODE_TYPE_REL": "26697eae00a0e6c7a514ab471759d75eff2abca60c0ee6719036470dc1a8f272",
    "KINSHIP_CODES": "382f41c1327734e8b06fe84b3ac757a2a29cf5c2d77858a3a05b8571c3cb75b6",
    "ETHNICITY_TRIBE_CODES": "c84cd9559f62440f6e0c0df9112647d1e1bf46733808e0be63f78dac2386eca7",
    "BIOG_INST_DATA": "dbef1e65452c751a6e7a8a48d667c94a6f5a17b3697a1fa6f79440d0afc44c51",
    "NIAN_HAO": "35f92ea64aaf41607b264568b997071505d248ad22d7e6ae09965f4a49b4331b",
    "SOCIAL_INSTITUTION_NAME_CODES": "036bbd78c1eb514d4c04e095c7da9520303b289d6d22825cfc1d8f0771d74adb",
    "OFFICE_TYPE_TREE": "ef9f125afa1115cdf841452e14525241464d085338e68bba9d7a0feede79335c"
}
EXPECT_ROWS = {
    "EVENTS_DATA": 427,
    "ASSOC_CODE_TYPE_REL": 463,
    "KINSHIP_CODES": 488,
    "ETHNICITY_TRIBE_CODES": 498,
    "BIOG_INST_DATA": 571,
    "NIAN_HAO": 682,
    "SOCIAL_INSTITUTION_NAME_CODES": 2603,
    "OFFICE_TYPE_TREE": 2742
}


def canon(sch, rows, n):
    lim = UnorderedLimits()
    h = hashlib.sha256()
    h.update(header_bytes(sch))
    for f in sorted(encode_unordered_row(sch, tuple(r), limits=lim) for r in rows):
        h.update(f)
    h.update(trailer_bytes(n))
    return h.hexdigest()


def main():
    mp = json.load(open(MAP))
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
        # The payload is a line-oriented TSV consumed by COPY, so a raw LF/CR/TAB inside a
        # value would forge extra rows or columns. Escape them; NULL stays \N.
        # KINSHIP_CODES really contains such values ('\t\r\nNot Applicable'), which the
        # entry's line-count gate caught. Escaping changes payload bytes only -- it cannot
        # change the canonical digest, which is computed from the RAW sqlite values above.
        def esc(s):
            return (s.replace("\\", "\\\\").replace("\t", "\\t")
                     .replace("\n", "\\n").replace("\r", "\\r"))
        lines = []
        for r in rows:
            cells = []
            for v in r:
                if v is None: cells.append("\\N")
                elif isinstance(v, bool): cells.append("1" if v else "0")
                else: cells.append(esc(str(v)))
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
    (OUT / "contract-eight-tables.json").write_text(json.dumps(
        {"version": 1, "release_id": "2026-11-29-batch8-8474",
         "batch_dir": BATCH, "out_dir_on_host": str(OUT),
         "mapping_contract_sha256": MAPPING_SHA,
         "total_expected_rows": sum(EXPECT_ROWS.values()),
         "tables": contract}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("contract written; total rows =", sum(EXPECT_ROWS.values()))


main()
