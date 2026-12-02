#!/bin/bash
set -uo pipefail
NT="/opt/mydocker/xiangrugu/data/var/b-batch/spatial-657-20261203"
IMG="xiangrugu:runtime-spatial-mapinfo-20261120-a"
mkdir -p "$NT/work/p72"
mapfile -t SUFS < <(python3 -c "
import json
w=json.load(open('/tmp/release-72-whitelist.json'))['objects']
for o in sorted(w,key=lambda x:x['table']):
    s=o['table'][-8:]
    if s not in ('885c243c','bad62dd5'): print(s)
")
echo "待生成对象数: ${#SUFS[@]}"
N=0; OK=0; FAIL=0
: > "$NT/work/p72/gen-all.log"
for S in "${SUFS[@]}"; do
  N=$((N+1))
  W="$NT/work/p72/$S"
  rm -rf "$W"; mkdir -p "$W"
  docker run --rm -i --network none --memory 4g \
    -e XG_REPO=/work/repo -e XG_CONTRACT=/work/contract-657.json \
    -e XG_OUT="/work/p72/$S" -e PYTHONPATH=/work/tools:/work/repo \
    -v /mnt/wd61workmetadata/usedata:/mnt/wd61workmetadata/usedata:ro \
    -v "$NT/work":/work "$IMG" \
    python3 /work/tools/load.py "$S" < /dev/null > "$W/gen.log" 2>&1
  RC=$?
  if [ $RC -eq 0 ] && [ -s "$W/copy.tsv" ]; then
    ROWS=$(wc -l < "$W/copy.tsv")
    echo "$S rc=$RC rows=$ROWS OK" >> "$NT/work/p72/gen-all.log"
    OK=$((OK+1))
  else
    echo "$S rc=$RC FAIL $(grep -v NOTICE "$W/gen.log" | head -2 | tr '\n' ' ')" >> "$NT/work/p72/gen-all.log"
    FAIL=$((FAIL+1))
  fi
  if [ $((N % 10)) -eq 0 ]; then echo "  进度 $N/${#SUFS[@]}  ok=$OK fail=$FAIL"; fi
done
echo "总计 $N  成功 $OK  失败 $FAIL"
echo "=== 失败明细 ==="
grep FAIL "$NT/work/p72/gen-all.log" || echo "无"
