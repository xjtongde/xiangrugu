#!/usr/bin/env python3
"""Build contract + payload for TEXT_INSTANCE_DATA (9817 rows, 31 cols).

Reuses the structure of .batch8-8474-20261129/build-artifacts.py, narrowed to ONE table.

PATH DISCIPLINE: every path derives from the single (BATCH, HOST_ROOT) pair below.
Nothing else in this file retypes a batch path.

COLUMN ORDER vs PK ORDER
------------------------
`columns` in the contract are emitted sorted by source_ordinal; array position IS the
source ordinal. The primary key is built from source_pk_ordinal -- the two are NOT the
same thing and must never be mixed (batch 8474 had tables whose PK order was the
reverse of column order).

TSV ESCAPING
------------
The payload is line-oriented, so a raw TAB/CR/LF inside a value would forge extra
columns or rows. Every such byte is escaped (\\t \\r \\n) and reversed by the readback.
This table currently contains none of them (verified: TAB=0 CR=0 LF=0), but the escaping
stays so the artifact remains correct if the source ever carries them, and the four-value
self-test exercises that path explicitly.

NULL is written as the COPY null marker \\N. A value that is LITERALLY the two
characters backslash+N is written \\\\N so the two can never be confused.
"""
import hashlib
import json
import pathlib
import sqlite3
import sys

sys.path.insert(0, "/app/datamgmt/src")
from xiangrugu_datamgmt.unordered_values import (  # noqa: E402
    UnorderedSchema, UnorderedColumn, UnorderedLimits, header_bytes, trailer_bytes,
    encode_unordered_row)

# ── single source of truth for paths ───────────────────────────────────────────
# This script runs INSIDE the container, so every path here is the CONTAINER view.
# The bind mounts are: $VAR/$BATCH -> /data/var-b-ti (artifacts, written here),
#                      usedata      -> /src        (authoritative source, read-only),
#                      mapping      -> /data/var-b-ti-mapping/mapping-target.draft.json
BATCH = "text-instance-9817"
CONTAINER_ROOT = pathlib.Path("/data/var-b-ti")                        # artifacts dir
OUT = CONTAINER_ROOT
MAPPING = pathlib.Path("/data/var-b-ti-mapping/mapping-target.draft.json")
SRC = pathlib.Path("/src/harvard/cbdb/cbdb_20260919.sqlite3")          # in build container

SOURCE_MEMBER_RULE = "m007906"
SOURCE_MEMBER_REL = "harvard/cbdb/cbdb_20260919.sqlite3"
SOURCE_FILE_SHA = "bde1bb8eece3820d9e236c1d6b0f07d847d339669d4a85d79cd7252d58d83400"
SOURCE_FILE_SIZE = 586485760
TABLE = "TEXT_INSTANCE_DATA"
EXPECT_ROWS = 9817
EXPECT_COLS = 31
ADJUDICATED = "8d0d31e5c3a228bdf01d39a4366154060f30dae79e672ca494278d4339dbc79e"


def canon(sch, rows, n):
    lim = UnorderedLimits()
    h = hashlib.sha256()
    h.update(header_bytes(sch))
    for f in sorted(encode_unordered_row(sch, tuple(r), limits=lim) for r in rows):
        h.update(f)
    h.update(trailer_bytes(n))
    return h.hexdigest()


def esc(s):
    """Escape only TAB/CR/LF for the line-oriented TSV (reversed by the readback)."""
    return (s.replace("\t", "\\t").replace("\n", "\\n").replace("\r", "\\r"))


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
    # source_object_id is READ FROM THE FILE, never retyped
    source_object_id = e["source_object_id"]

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
            raise SystemExit("source column missing: %s" % c["source_name"])
        s = s[0]
        # nullability, PK membership and PK position must all agree with the SOURCE
        if bool(s[3]) != (not c["target_nullable_candidate"]):
            raise SystemExit("nullability drift %s src=%s map=%s"
                             % (c["source_name"], s[3], c["target_nullable_candidate"]))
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

    sch = UnorderedSchema(source_object_id=source_object_id, columns=tuple(
        UnorderedColumn(source_ordinal=i, column_key=c["column_identity"],
                        pg_type=c["approved_type"],
                        allow_null_value=c["target_nullable_candidate"])
        for i, c in enumerate(cols)))
    # digest over RAW sqlite values: bigint stays int (a str would raise unsupported_type)
    digest = canon(sch, [tuple(r) for r in rows], len(rows))
    if digest != ADJUDICATED:
        raise SystemExit("source digest drifted: %s != %s" % (digest, ADJUDICATED))

    lines = []
    for r in rows:
        cells = []
        for v in r:
            if v is None:
                cells.append("\\N")               # COPY null marker
            elif isinstance(v, bool):
                cells.append("1" if v else "0")
            elif isinstance(v, str):
                # a value that IS literally backslash-N must not become a NULL
                cells.append("\\\\N" if v == "\\N" else esc(v))
            else:
                cells.append(str(v))
        lines.append("\t".join(cells))
    payload = (("\n".join(lines) + "\n").encode("utf-8") if lines else b"")

    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / ("%s.payload.tsv" % TABLE)).write_bytes(payload)

    # PK order comes from source_pk_ordinal, NOT from column position
    pkcols = sorted([c for c in cols if c.get("source_pk_ordinal")],
                    key=lambda c: c["source_pk_ordinal"])
    pk = [c["target_name_candidate"] for c in pkcols]

    contract = {
        "version": 1,
        "release_id": "2026-11-29-text-instance-9817",
        "batch_dir": BATCH,
        "out_dir_on_container": str(OUT),
        "source_member_rule_id": SOURCE_MEMBER_RULE,
        "source_member_rel_path": SOURCE_MEMBER_REL,
        "source_file_sha256": SOURCE_FILE_SHA,
        "source_file_size": SOURCE_FILE_SIZE,
        "total_expected_rows": EXPECT_ROWS,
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
    (OUT / "contract-text-instance.json").write_text(
        json.dumps(contract, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print("%-22s rows=%-5d cols=%-3d payload_sha=%s… pk=%s"
          % (TABLE, len(rows), len(cols), contract["tables"][TABLE]["payload_sha256"][:16], pk))
    print("SOURCE_OBJECT_ID=%s" % source_object_id)
    print("CANONICAL=%s" % digest)
    print("contract written; total rows =", len(rows))


main()