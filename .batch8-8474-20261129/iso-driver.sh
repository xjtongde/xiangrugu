#!/bin/bash
# Isolation driver for batch8-8474 on host 32 (run via: bash -s < this file).
# PATH DISCIPLINE: HOST_DIR derives ONCE from VAR + BATCH; nothing below retypes it.
set -e
VAR=/opt/mydocker/xiangrugu/data/var/b-batch
BATCH=batch8-8474
HOST_DIR=$VAR/$BATCH
IMG=xiangrugu@sha256:2ba6c23602bc1e176607ab8d56fa53f0110b6a33ac2fff25f205837626350d03
NET=xrg-iso-a02-b8
CONTAINER_DIR=/data-var-bb
MODE="${1:-selftest}"          # selftest | A
CASEP="${2:-A}"

IP=$(docker inspect xrg-iso-pg-a02-b8 --format '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}')
echo "ISO_PG_IP=$IP"
cp /opt/mydocker/xiangrugu/secrets/xrg_loader_password "$HOST_DIR/.pw"
chmod 400 "$HOST_DIR/.pw"
test -r "$HOST_DIR/load-$BATCH.py" || { echo "MISSING load-$BATCH.py"; exit 1; }

if [ "$MODE" = "selftest" ]; then
  docker run --rm -i --network "$NET" -v "$HOST_DIR":$CONTAINER_DIR:rw \
    --entrypoint sh "$IMG" -c \
    "cp $CONTAINER_DIR/load-$BATCH.py /e.py; python3 -u /e.py --selftest $IP; RC=\$?; rm -f $CONTAINER_DIR/.pw; exit \$RC" </dev/null
else
  docker run --rm -i --network "$NET" -v "$HOST_DIR":$CONTAINER_DIR:rw \
    --entrypoint sh "$IMG" -c \
    "cp $CONTAINER_DIR/load-$BATCH.py /e.py; python3 -u /e.py $CASEP $IP; RC=\$?; rm -f $CONTAINER_DIR/.pw; exit \$RC" </dev/null
fi
RC=$?
echo "ISO_ENTRY_RC=$RC"
exit $RC