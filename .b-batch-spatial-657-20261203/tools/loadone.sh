#!/bin/bash
# Load one object end to end: generate payload, create table, COPY, build geometry.
#
# Exit status is the contract here. Every step is checked and no psql output goes through a
# pipe, so $? is the operation's own status rather than the status of whatever formatted it.
# The table's existence and row count are read back from the catalog and the data; the
# loader reporting success is not accepted as evidence that it succeeded.
#
# Usage: loadone.sh <workroot> <suffix> [target_schema]
#   target_schema places the table in a separate schema for an independent target. The table
#   name is 63 characters already - PostgreSQL's identifier limit - so a name suffix would be
#   truncated and the load would silently overwrite the existing table.
set -uo pipefail

NT="$1"; SUF="$2"; SC="${3:-}"

PG="xrg-iso-spatial-pg"
DB=xiangrugu

# per-object working directory on the host, mounted at /work/run/<suf> in the container.
# Two objects loaded at the same time must not touch a shared file.
HOSTWORK="$NT/work/run/$SUF"
rm -rf "$HOSTWORK"; mkdir -p "$HOSTWORK"

fail() { echo "FAIL[$SUF]: $*"; exit 1; }

psql_f() {   # run a SQL file with error stop; stderr passes through unfiltered
  docker exec -i "$PG" psql -U postgres -d "$DB" -X -q \
    -v ON_ERROR_STOP=1 -v VERBOSITY=verbose -f - < "$1"
}
psql_c() {   # single query, unaligned, error stop
  docker exec -i "$PG" psql -U postgres -d "$DB" -X -q -t -A \
    -v ON_ERROR_STOP=1 -c "$1"
}

# ---- 1. generate payload ---------------------------------------------------
if ! docker run --rm -i --network none --memory 4g \
       -e XG_REPO=/work/repo -e XG_CONTRACT=/work/contract-657.json \
       -e XG_OUT="/work/run/$SUF" -e PYTHONPATH=/work/tools:/work/repo \
       -v /mnt/wd61workmetadata/usedata:/mnt/wd61workmetadata/usedata:ro \
       -v "$NT/work":/work \
       xiangrugu:runtime-spatial-mapinfo-20261120-a \
       python3 /work/tools/load.py "$SUF" > "$HOSTWORK/gen.log" 2>&1; then
  cat "$HOSTWORK/gen.log" >&2
  fail "payload generation failed"
fi

TABLE=$(sed -n 's/^--TABLE //p' "$HOSTWORK/gen.log" | head -1)
[ -n "$TABLE" ] || fail "generator did not report a table name"
for f in ddl.sql copy.tsv copy.sql post.sql; do
  [ -f "$HOSTWORK/$f" ] || fail "missing $f"
done

# an independent target is a separate schema with the same table name; never a suffixed
# name, which would truncate back to the original
if [ -n "$SC" ]; then
  docker exec -i "$PG" psql -U postgres -d "$DB" -X -q -v ON_ERROR_STOP=1 \
    -c "CREATE SCHEMA IF NOT EXISTS \"$SC\"" >/dev/null || fail "cannot create schema $SC"
  TARGET="$SC.\"$TABLE\""
  QUALIFIED="$SC.\"$TABLE\""
  CATALOG_SCHEMA="$SC"; CATALOG_NAME="$TABLE"
else
  TARGET="$TABLE"
  QUALIFIED="\"$TABLE\""
  CATALOG_SCHEMA="public"; CATALOG_NAME="$TABLE"
fi

# rewrite the identifiers into the per-object files; the originals stay as generated
for f in ddl copy post; do
  sed "s/$TABLE/$QUALIFIED/g" "$HOSTWORK/$f.sql" > "$HOSTWORK/$f.t.sql"
done

# ---- 2. create table, then confirm in the catalog -------------------------
if ! psql_f "$HOSTWORK/ddl.t.sql" > "$HOSTWORK/ddl.out" 2>&1; then
  cat "$HOSTWORK/ddl.out" >&2; fail "DDL failed"
fi
N=$(psql_c "SELECT count(*) FROM information_schema.tables
            WHERE table_schema='$CATALOG_SCHEMA' AND table_name='$CATALOG_NAME'") \
  || fail "catalog lookup failed"
[ "$N" = "1" ] || fail "table $CATALOG_SCHEMA.$CATALOG_NAME absent after CREATE (count=$N)"

# ---- 3. COPY ---------------------------------------------------------------
docker cp "$HOSTWORK/copy.tsv" "$PG:/tmp/copy.tsv" >/dev/null || fail "payload into instance failed"
if ! psql_f "$HOSTWORK/copy.t.sql" > "$HOSTWORK/copy.out" 2>&1; then
  cat "$HOSTWORK/copy.out" >&2; fail "COPY failed"
fi

# ---- 4. geometry build -----------------------------------------------------
if ! psql_f "$HOSTWORK/post.t.sql" > "$HOSTWORK/post.out" 2>&1; then
  cat "$HOSTWORK/post.out" >&2; fail "geometry build failed"
fi

# ---- 5. rows against the contract -----------------------------------------
GOT=$(psql_c "SELECT count(*) FROM $QUALIFIED") || fail "row count query failed"
[ -n "$GOT" ] || fail "row count empty"
EXPECT=$(python3 - "$NT/work/contract-657.json" "$TABLE" <<'PY'
import json, sys
for o in json.load(open(sys.argv[1])):
    if o["table"] == sys.argv[2]:
        print(o["records"]); break
PY
)
[ -n "$EXPECT" ] || fail "object not found in contract"
[ "$GOT" = "$EXPECT" ] || fail "rows $GOT != contract $EXPECT"

echo "OK[$SUF]: table=$CATALOG_SCHEMA.$CATALOG_NAME rows=$GOT"
exit 0
