#!/bin/bash
set -uo pipefail
PG="docker exec -i xrg-iso-spatial-pg psql -U postgres -d xiangrugu -X -q -t -A -v ON_ERROR_STOP=1"
T1=harvard_u2d_full_u2f_doi_u5f_10_u5f_7910_u2f_dvn_u2f___885c243c
T2=harvard_u2d_full_u2f_doi_u5f_10_u5f_7910_u2f_dvn_u2f___bad62dd5
run() { python3 /tmp/verify2.py "$@" 2>&1 | grep -E '差异总计|ALL_OK' | tr '\n' ' '; echo; }
echo "① 未篡改"; run 885c243c bad62dd5
echo "② 坐标偏移 1e-9 ×3 行"
$PG <<SQL
UPDATE r72."$T1" SET sg_geom = ST_Translate(sg_geom,1e-9,0) WHERE sg_row<=3;
SQL
run 885c243c
$PG <<SQL
UPDATE r72."$T1" SET sg_geom = ST_Translate(sg_geom,-1e-9,0) WHERE sg_row<=3;
SQL
echo "③ 属性值篡改"
$PG <<SQL
UPDATE r72."$T1" SET name_py='XXX' WHERE sg_row=1;
SQL
run 885c243c
$PG <<SQL
UPDATE r72."$T1" SET name_py='Min Guo' WHERE sg_row=1;
SQL
echo "④ Z 值篡改"
$PG <<SQL
UPDATE r72."$T2" SET sg_geom=ST_GeomFromText(replace(ST_AsText(sg_geom),' 0)',' 5)')) WHERE sg_row=1;
SQL
run bad62dd5
echo "⑤ 恢复后复验"
bash /tmp/loadtwo.sh >/dev/null 2>&1
run 885c243c bad62dd5
