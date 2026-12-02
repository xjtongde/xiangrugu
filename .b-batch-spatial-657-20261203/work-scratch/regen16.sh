#!/bin/bash
set -uo pipefail
NT="/opt/mydocker/xiangrugu/data/var/b-batch/spatial-657-20261203"
IMG="xiangrugu:runtime-spatial-mapinfo-20261120-a"
SUFS="05959c2b 212936df 235e5633 25d12fb7 3eb5ad68 3fa3a37b 467d9024 5a8f0ee1 6e9b5ca7 751426c9 8c373562 a46f981c cb83a1eb cb8506bb e8792589 fa6bf3e1"
for S in $SUFS; do
  W="$NT/work/p72/$S"
  rm -rf "$W"; mkdir -p "$W"
  docker run --rm -i --network none --memory 4g \
    -e XG_REPO=/work/repo -e XG_CONTRACT=/work/contract-657.json \
    -e XG_OUT="/work/p72/$S" -e PYTHONPATH=/work/tools:/work/repo \
    -v /mnt/wd61workmetadata/usedata:/mnt/wd61workmetadata/usedata:ro \
    -v "$NT/work":/work "$IMG" \
    python3 /work/tools/load.py "$S" < /dev/null > "$W/gen.log" 2>&1
  RC=$?
  N=$(python3 -c "import json;print(json.load(open('$W/undecodable.json'))['count'])" 2>/dev/null || echo 0)
  ROWS=$(wc -l < "$W/copy.tsv" 2>/dev/null || echo 0)
  echo "$S rc=$RC rows=$ROWS undecodable=$N"
done
