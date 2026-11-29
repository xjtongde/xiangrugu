#!/bin/bash
# 隔离用例入口（A=成功 / B=中途失败回滚）—— 十张字典表，1329 行。
#
# PATH DISCIPLINE: HOST_DIR and CONTAINER_DIR are derived ONCE from BATCH below.
# No other line in this file or in the entry it ships may hardcode the batch path.
set +x
BATCH=dict10-1329
HV=/opt/mydocker/xiangrugu/data/var/b-batch
HOST_DIR=$HV/$BATCH                 # host-32 view (single derivation)
CONTAINER_DIR=/data-var-bb          # container view of $HOST_DIR (single derivation)
IMG=xiangrugu@sha256:2ba6c23602bc1e176607ab8d56fa53f0110b6a33ac2fff25f205837626350d03
NET=xrg-iso-a02-d1329

CASE="${1:-A}"; IP="$2"
[ -n "$IP" ] || { echo "usage: $0 <A|B> <iso_ip>"; exit 64; }
case "$CASE" in A|B) ;; *) echo "case must be A or B"; exit 64;; esac
test -r "$HOST_DIR/.pw" || { echo "PW_FILE_MISSING"; exit 1; }

TABLES="OFFICE_CATEGORIES POSSESSION_DATA POSSESSION_ADDR DYNASTIES APPOINTMENT_CODE_TYPE_REL \
TEXT_TYPE TEXT_BIBLCAT_CODE_TYPE_REL KIN_MOURNING_STEPS ENTRY_CODE_TYPE_REL STATUS_CODE_TYPE_REL"

echo "--- path assertion before run (derived from BATCH=$BATCH) ---"
missing=0
for f in contract-ten-tables.json; do
  [ -r "$HOST_DIR/$f" ] || { echo "MISSING $f"; missing=1; }
done
for t in $TABLES; do
  [ -r "$HOST_DIR/$t.payload.tsv" ] || { echo "MISSING $t.payload.tsv"; missing=1; }
done
[ "$missing" -eq 0 ] || exit 1
echo "HOST_PATHS_OK (11 files under $HOST_DIR)"

docker run --rm -i --network "$NET" -v "$HOST_DIR":/data-var-bb:rw \
  --entrypoint sh "$IMG" -c \
  "cp $CONTAINER_DIR/load-$BATCH.py /e.py; python3 -u /e.py $CASE $IP; RC=\$?; rm -f $CONTAINER_DIR/.pw; exit \$RC" </dev/null
RC=$?; echo "ISO_ENTRY_RC=$RC"; exit "$RC"
