#!/usr/bin/env python3
"""Build contract + payloads for ten CBDB dictionary tables (batch 1283 rows).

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
BATCH = "dict10-1283"
HOST_ROOT = pathlib.Path("/opt/mydocker/xiangrugu/data/var/b-batch")   # host 32 view
OUT = HOST_ROOT / BATCH                                                # artifacts dir
MAP = pathlib.Path("/tmp/map1283.json")                                # mapping copy
SRC = pathlib.Path("/src/harvard/cbdb/cbdb_20260919.sqlite3")          # in build container
MAPPING_SHA = "297b7c766baa40cc660f262e1ac433973d5d8bdde8c28eb2aca90733bfaec7d9"

TABLES = ["SCHOLARLYTOPIC_CODES", "HOUSEHOLD_STATUS_CODES", "ASSOC_TYPES",
          "TEXT_BIBLCAT_TYPES", "GANZHI_CODES", "APPOINTMENT_CODES", "CHORONYM_CODES",
          "ADMIN_CAT_CODES", "ENTRY_CODES", "STATUS_CODES"]
ADJUDICATED = {
    "SCHOLARLYTOPIC_CODES":   "384095102579933c781bb30438a893c9f63216dd33ad7901eda846963583ef02",
    "HOUSEHOLD_STATUS_CODES": "7553c9a44ad5d2cc574b59685a2b56c83fa4736e9e06112ba23baf6196682e9c",
    "ASSOC_TYPES":            "a9f66b5b859458239ffa0aa71f4a40c660dddd731a42eaeed45397195c76bb8b",
    "TEXT_BIBLCAT_TYPES":     "a9e35aeef9cbd56d581331d49604431b4fda16fc2172afa0bda424bc22be82a7",
    "GANZHI_CODES":           "6c0603e722c0a11d1f4f958933b24e65325f2b908a66b4ef0ac861995e5c6a10",
    "APPOINTMENT_CODES":      "2c813cc0b7b1e9ae77afe6a8daf66dbb77a7d89a1bfb63245269d86926498876",
    "CHORONYM_CODES":         "4dd13a280d86959f91da7fbeda7ee5843c6fe2caac9926201f094b86ed494ef2",
    "ADMIN_CAT_CODES":        "116db82fd8674c6390edad1feb027be432c9d1a0543e702fc2c3d3fc93d60d32",
    "ENTRY_CODES":            "2741049eb62d1ea0ed75ceea32e974b7c808180fe8137659e8026e42def0e89d",
    "STATUS_CODES":           "f958ee244d8328d54e1cc1cc1ffa0067f9203c08334b379b03907b318fe70b39"}
EXPECT_ROWS = {"SCHOLARLYTOPIC_CODES": 32, "HOUSEHOLD_STATUS_CODES": 34, "ASSOC_TYPES": 45,
               "TEXT_BIBLCAT_TYPES": 51, "GANZHI_CODES": 61, "APPOINTMENT_CODES": 116,
               "CHORONYM_CODES": 173, "ADMIN_CAT_CODES": 213, "ENTRY_CODES": 273,
               "STATUS_CODES": 285}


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
            # PK membership AND position must agree with source. PRAGMA pk reports
            # 0 for non-PK columns and 1..N for composite-PK positions, so compare the
            # INTEGER POSITION, not a booleanised "is it first?". The previous
            # `bool(s[5]) == (c['source_pk_ordinal'] == 1)` was wrong in BOTH directions:
            # a composite PK column at position 2 with a correct contract (2) was
            # rejected, and the same column with a swapped contract (1) was accepted.
            assert 'source_pk_ordinal' in c, \
                "%s.%s contract missing source_pk_ordinal" % (t, c['source_name'])
            src_pk_pos = s[5]
            map_pk_pos = c['source_pk_ordinal']
            assert isinstance(src_pk_pos, int) and isinstance(map_pk_pos, int) \
                and not isinstance(src_pk_pos, bool) and not isinstance(map_pk_pos, bool), \
                "%s.%s pk position not a plain int src=%r map=%r" % (
                    t, c['source_name'], src_pk_pos, map_pk_pos)
            assert src_pk_pos >= 0 and map_pk_pos >= 0, \
                "%s.%s negative pk position src=%r map=%r" % (
                    t, c['source_name'], src_pk_pos, map_pk_pos)
            assert src_pk_pos == map_pk_pos, \
                "%s.%s pk drift src_pos=%r map_ord=%r" % (
                    t, c['source_name'], src_pk_pos, map_pk_pos)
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
        # composite PK: order by POSITION, not "is it first?" -- `== 1` silently keeps
        # only PK column #1 and drops the rest.
        pk = [c['target_name_candidate']
              for c in sorted((c for c in cols if c['source_pk_ordinal'] > 0),
                              key=lambda c: c['source_pk_ordinal'])]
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
        {"version": 1, "release_id": "2026-11-29-dict10-1283",
         "batch_dir": BATCH, "out_dir_on_host": str(OUT),
         "mapping_contract_sha256": MAPPING_SHA,
         "total_expected_rows": sum(EXPECT_ROWS.values()),
         "tables": contract}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("contract written; total rows =", sum(EXPECT_ROWS.values()))


main()
