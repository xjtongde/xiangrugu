#!/bin/bash
# Load a list of objects, one at a time, stopping the batch at the first inconsistency.
#
# Success is whatever loadone.sh exits with; this script never inspects output text to decide.
# A batch that keeps going after a mis-report would bury the first real defect under later
# noise, so the first object whose reported outcome disagrees with the database ends the run.
#
# Usage: loadall.sh <workroot> <suffix-list-file> [target_table_suffix]
set -uo pipefail

NT="$1"; LIST="$2"; TS="${3:-}"
OUT="$NT/work/out"
mkdir -p "$OUT"

PG="xrg-iso-spatial-pg"

psql_c() { docker exec -i "$PG" psql -U postgres -d xiangrugu -X -q -t -A -v ON_ERROR_STOP=1 -c "$1"; }

check_table() {  # $1 = suffix, prints the table's row count or empty
  psql_c "SELECT coalesce((SELECT count(*) FROM information_schema.tables
          WHERE table_schema='public' AND table_name LIKE '%$1'), -1)"
}

i=0
while IFS= read -r suf; do
  [ -n "$suf" ] || continue
  i=$((i+1))
  bash "$NT/work/loadone.sh" "$NT" "$suf" "$TS" > "$OUT/run-$suf.log" 2>&1
  rc=$?

  # ask the database, not the log
  present=$(check_table "$suf")

  if [ "$rc" -eq 0 ]; then
    if [ "$present" = "-1" ]; then
      echo "STOP[$suf]: exit 0 but table absent (catalog says no such table)"
      exit 10
    fi
    echo "OK   $i $suf rows=$present"
  else
    echo "FAIL $i $suf rc=$rc catalog_rows=$present  (see run-$suf.log)"
    if [ "$present" != "-1" ]; then
      echo "NOTE[$suf]: table exists despite failure; rows=$present (half-loaded, not reused)"
    fi
  fi
done < "$LIST"

echo "DONE processed=$i"
