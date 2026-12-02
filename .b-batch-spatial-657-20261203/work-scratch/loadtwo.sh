#!/bin/bash
set -uo pipefail
NT="/opt/mydocker/xiangrugu/data/var/b-batch/spatial-657-20261203"
for S in 885c243c bad62dd5; do
  W="$NT/work/p72/$S"
  TBL=$(grep -o 'CREATE TABLE [^ (]*' "$W/ddl.sql" | sed 's/CREATE TABLE //')
  COLSLIST=$(python3 -c "
import re,sys
t=open(sys.argv[1]).read()
print(re.search(r'\(([^)]*)\)', t).group(1))
" "$W/copy.sql")
  echo "--- $S  table=${TBL: -8}  cols=$(echo "$COLSLIST" | tr ',' '\n' | wc -l) ---"
  docker cp "$W/copy.tsv" xrg-iso-spatial-pg:/tmp/p72_$S.tsv >/dev/null
  docker cp "$W/ddl.sql"  xrg-iso-spatial-pg:/tmp/p72_${S}_ddl.sql >/dev/null
  docker cp "$W/post.sql" xrg-iso-spatial-pg:/tmp/p72_${S}_post.sql >/dev/null
  docker exec -i xrg-iso-spatial-pg psql -U postgres -d xiangrugu -X -q -t -A -v ON_ERROR_STOP=1 \
    > "$W/load.out" 2>&1 <<SQL
SET search_path TO r72, public;
BEGIN;
\i /tmp/p72_${S}_ddl.sql
\copy ${TBL} (${COLSLIST}) FROM '/tmp/p72_${S}.tsv' WITH (FORMAT text, DELIMITER E'\x1f')
\i /tmp/p72_${S}_post.sql
SELECT 'ROWS=' || count(*) FROM ${TBL};
SELECT 'GEOM=' || count(sg_geom) FROM ${TBL};
SELECT 'NULLGEOM=' || count(*) FROM ${TBL} WHERE sg_geom IS NULL;
SELECT 'INVALID=' || count(*) FROM ${TBL} WHERE sg_geom IS NOT NULL AND NOT ST_IsValid(sg_geom);
SELECT 'NDIMS=' || coalesce(min(ST_NDims(sg_geom))::text,'-') || '/' || coalesce(max(ST_NDims(sg_geom))::text,'-') FROM ${TBL};
SELECT 'ZMG=' || coalesce(min(ST_Zmflag(sg_geom))::text,'-') || '/' || coalesce(max(ST_Zmflag(sg_geom))::text,'-') FROM ${TBL};
SELECT 'TYPE=' || postgis_typmod_type(atttypmod) || ' SRID=' || postgis_typmod_srid(atttypmod) FROM pg_attribute WHERE attrelid='r72.${TBL}'::regclass AND attname='sg_geom';
COMMIT;
SQL
  echo "rc=$?"
  grep -vE '^$|NOTICE' "$W/load.out"
done
