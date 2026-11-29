#!/usr/bin/env python3
"""Build contract + payload for ADDR_CODES (30157 rows, 16 cols).

Structure reused from .batch8-8474-20261129/build-artifacts.py and text-instance-9817,
narrowed to ONE table. NEW in this batch: two `double precision` columns (x_coord,
y_coord).

DOUBLE PRECISION HANDLING (the new problem)
-------------------------------------------
The canonical encoder (unordered_values.py) packs a double with struct.pack(">d", v) and
demands `type(v) is float and math.isfinite(v)`. So the digest is defined on the EXACT
IEEE-754 bits, not on a printed decimal. A decimal repr would round-trip wrongly for
values that need 17 significant digits, so the payload stores each double as its
`float.hex()` form (exact, parses back to the identical bit pattern via float.fromhex),
NOT as a decimal literal. The readback side takes the binary straight out of PostgreSQL
with float8send() so no decimal text is ever involved.

COLUMN ORDER vs PK ORDER: `columns` are emitted sorted by source_ordinal (array position
IS the ordinal); the primary key is built separately from source_pk_ordinal.

TSV ESCAPING: TAB/CR/LF are escaped (\\t \\r \\n) because the payload is line oriented.
NULL is the COPY marker \\N; a value that is literally backslash+N is written \\\\N.
"""
import hashlib
import json
import math
import pathlib
import sqlite3
import sys

sys.path.insert(0, "/app/datamgmt/src")
from xiangrugu_datamgmt.unordered_values import (  # noqa: E402
    UnorderedSchema, UnorderedColumn, UnorderedLimits, header_bytes, trailer_bytes,
    encode_unordered_row)

# ── single source of truth for paths (container view) ──────────────────────────
BATCH = "addr-codes-30157"
CONTAINER_ROOT = pathlib.Path("/data-var-ac")                        # artifacts dir
OUT = CONTAINER_ROOT
MAPPING = pathlib.Path("/data-var-ac-map/mapping-target.draft.json")
SRC = pathlib.Path("/src/harvard/cbdb/cbdb_20260919.sqlite3")

SOURCE_MEMBER_RULE = "m007906"
SOURCE_MEMBER_REL = "harvard/cbdb/cbdb_20260919.sqlite3"
SOURCE_FILE_SHA = "bde1bb8eece3820d9e236c1d6b0f07d847d339669d4a85d79cd7252d58d83400"
SOURCE_FILE_SIZE = 586485760
TABLE = "ADDR_CODES"
EXPECT_ROWS = 30157
EXPECT_COLS = 16
ADJUDICATED = "dfa619a7c3ca6cb04763abfe0867a538dba6474cd88244bdfcbcffddc9d8027b"


def canon(sch, rows, n):
    lim = UnorderedLimits()
    h = hashlib.sha256()
    h.update(header_bytes(sch))
    for f in sorted(encode_unordered_row(sch, tuple(r), limits=lim) for r in rows):
        h.update(f)
    h.update(trailer_bytes(n))
    return h.hexdigest()


def esc(s):
    return s.replace("\t", "\\t").replace("\n", "\\n").replace("\r", "\\r")


def main():
    mp = json.loads(MAPPING.read_text())
    ents = []

    def walk(o):
        if isinstance(o, dict):
            if o.get("source_object_name") == TABLE:
                ents.append(o)
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)

    walk(mp)
    if len(ents) != 1:
        raise SystemExit("mapping must contain exactly one %s entry, got %d" % (TABLE, len(ents)))
    e = ents[0]
    source_object_id = e["source_object_id"]          # READ FROM FILE, never retyped

    cols = sorted(e["columns"], key=lambda c: c["source_ordinal"])
    if len(cols) != EXPECT_COLS:
        raise SystemExit("column count %d != %d" % (len(cols), EXPECT_COLS))
    for i, c in enumerate(cols):
        if c["source_ordinal"] != i:
            raise SystemExit("source_ordinal not contiguous at %d" % i)

    con = sqlite3.connect("file:%s?mode=ro&immutable=1" % SRC, uri=True)
    pragma = con.execute('PRAGMA table_info("%s")' % TABLE).fetchall()
    for c in cols:
        s = [r for r in pragma if r[1] == c["source_name"]]
        if len(s) != 1:
            raise SystemExit("source column missing/duplicated: %s" % c["source_name"])
        s = s[0]
        if bool(s[3]) != (not c["target_nullable_candidate"]):
            raise SystemExit("nullability drift %s" % c["source_name"])
        if (s[5] or None) != (c["source_pk_ordinal"] or None):
            raise SystemExit("pk ordinal drift %s src=%s map=%s"
                             % (c["source_name"], s[5], c["source_pk_ordinal"]))
        if s[0] != c["source_ordinal"]:
            raise SystemExit("source ordinal drift %s" % c["source_name"])

    names = [c["source_name"] for c in cols]
    rows = con.execute('select %s from "%s" order by %s' % (
        ", ".join('"%s"' % n for n in names), TABLE, '"%s"' % names[0])).fetchall()
    if len(rows) != EXPECT_ROWS:
        raise SystemExit("row count %d != %d" % (len(rows), EXPECT_ROWS))

    # every double column value must be a finite float or NULL before we can encode
    for i, c in enumerate(cols):
        if c["approved_type"] == "double precision":
            for r in rows:
                v = r[i]
                if v is None:
                    continue
                if type(v) is not float or not math.isfinite(v):
                    raise SystemExit("non-finite double in %s: %r" % (c["source_name"], v))

    sch = UnorderedSchema(source_object_id=source_object_id, columns=tuple(
        UnorderedColumn(source_ordinal=i, column_key=c["column_identity"],
                        pg_type=c["approved_type"],
                        allow_null_value=c["target_nullable_candidate"])
        for i, c in enumerate(cols)))
    digest = canon(sch, [tuple(r) for r in rows], len(rows))
    if digest != ADJUDICATED:
        raise SystemExit("source digest drifted: %s != %s" % (digest, ADJUDICATED))

    lines = []
    for r in rows:
        cells = []
        for c, v in zip(cols, r):
            if v is None:
                cells.append("\\N")
            elif c["approved_type"] == "double precision":
                # exact IEEE-754 round-trip via hex; never a decimal literal
                cells.append("f:" + float(v).hex())
            elif c["approved_type"] == "bigint":
                if type(v) is not int:
                    raise SystemExit("bigint column %s holds %r" % (c["source_name"], v))
                cells.append(str(v))
            else:
                s = v if isinstance(v, str) else str(v)
                cells.append("\\\\N" if s == "\\N" else esc(s))
        lines.append("\t".join(cells))
    payload = (("\n".join(lines) + "\n").encode("utf-8") if lines else b"")

    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / ("%s.payload.tsv" % TABLE)).write_bytes(payload)

    pkcols = sorted([c for c in cols if c.get("source_pk_ordinal")],
                    key=lambda c: c["source_pk_ordinal"])
    pk = [c["target_name_candidate"] for c in pkcols]

    doubles = [c["target_name_candidate"] for c in cols if c["approved_type"] == "double precision"]
    contract = {
        "version": 1,
        "release_id": "2026-11-30-addr-codes-30157",
        "batch_dir": BATCH,
        "out_dir_on_container": str(OUT),
        "source_member_rule_id": SOURCE_MEMBER_RULE,
        "source_member_rel_path": SOURCE_MEMBER_REL,
        "source_file_sha256": SOURCE_FILE_SHA,
        "source_file_size": SOURCE_FILE_SIZE,
        "total_expected_rows": EXPECT_ROWS,
        "double_precision_columns": doubles,
        "tables": {
            TABLE: {
                "source_object_id": source_object_id,
                "target_schema": e["target_schema_candidate"],
                "target_table": e["target_table_candidate"],
                "expected_rows": len(rows),
                "source_canonical_sha256": digest,
                "payload_sha256": hashlib.sha256(payload).hexdigest(),
                "primary_key": {"columns_in_order": pk},
                "columns": [{"target_column": c["target_name_candidate"],
                             "source_name": c["source_name"],
                             "column_identity": c["column_identity"],
                             "pg_type": c["approved_type"],
                             "nullable": c["target_nullable_candidate"],
                             "source_notnull": bool([r for r in pragma
                                                      if r[1] == c["source_name"]][0][3]),
                             "source_ordinal": c["source_ordinal"],
                             "source_pk_ordinal": c["source_pk_ordinal"]}
                            for c in cols]}}}
    (OUT / "contract-addr-codes.json").write_text(
        json.dumps(contract, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print("%-12s rows=%-6d cols=%-3d doubles=%s" % (TABLE, len(rows), len(cols), doubles))
    print("payload_sha=%s" % contract["tables"][TABLE]["payload_sha256"])
    print("SOURCE_OBJECT_ID=%s" % source_object_id)
    print("PK=%s" % pk)
    print("CANONICAL=%s" % digest)


main()