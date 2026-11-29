#!/bin/bash
# Isolation bootstrap for text-instance-9817. Creates an internal docker network plus a
# throw-away PostgreSQL stand-in, and destroys both at the end of the box.
# PATH DISCIPLINE: every path derives from the (VAR, BATCH) pair below.
set -u
BATCH=addr-codes-30157
VAR=/opt/mydocker/xiangrugu/data/var/b-batch
DIR=$VAR/$BATCH
NET=xrg-iso-a02-ac2
PGNAME=xrg-iso-pg-a02-ac2
SECRET=/opt/mydocker/xiangrugu/secrets/xrg_loader_password

case "${1:-up}" in
up)
  docker network create --internal "$NET" || exit 1
  docker run -d --name "$PGNAME" --network "$NET" \
    -e POSTGRES_PASSWORD_FILE=/run/xrg_pw -e POSTGRES_DB=xiangrugu \
    -v "$SECRET":/run/xrg_pw:ro \
    postgres:18-bookworm || exit 1
  sleep 8
  PW=$(cat "$SECRET")
  docker exec -i -e "ISO_PW=$PW" "$PGNAME" bash -s <<'INNER'
set -e
psql -U postgres -d xiangrugu -v ON_ERROR_STOP=1 <<SQL
CREATE ROLE xrg_loader LOGIN PASSWORD '${ISO_PW}';
CREATE SCHEMA IF NOT EXISTS cbdb AUTHORIZATION xrg_loader;
GRANT ALL ON SCHEMA cbdb TO xrg_loader;
CREATE TABLE IF NOT EXISTS public.xrg_instance_marker(instance_id text);
INSERT INTO public.xrg_instance_marker SELECT '3d93fc7741f66f1f01aa250b25c4959addfe4c84df22ecbd0d0f82c13920c1fc'
  WHERE NOT EXISTS (SELECT 1 FROM public.xrg_instance_marker);
GRANT ALL ON public.xrg_instance_marker TO xrg_loader;
SQL
INNER
  docker exec -i "$PGNAME" psql -U postgres -v ON_ERROR_STOP=1 -d postgres -c \
    "ALTER DATABASE xiangrugu OWNER TO xrg_loader" >/dev/null
  docker exec -i "$PGNAME" psql -U postgres -d xiangrugu -tA -c \
    "SELECT rolname FROM pg_roles WHERE rolname='xrg_loader'" -c \
    "SELECT instance_id FROM public.xrg_instance_marker" -c \
    "SELECT nspname FROM pg_namespace WHERE nspname='cbdb'"
  echo "BOOTSTRAP_DONE"
  ;;
down)
  docker rm -f "$PGNAME"; echo "rm_rc=$?"
  docker network rm "$NET"; echo "net_rc=$?"
  rm -f "$DIR/.pw"
  docker ps -a --format '{{.Names}}' | grep -Ei 'iso|a02-ti' || echo NO_ISO_CONTAINERS
  docker network ls | grep -i 'xrg-iso' || echo NO_ISO_NETWORKS
  ls "$DIR/.pw" 2>/dev/null || echo PW_REMOVED
  ;;
*) echo "usage: $0 {up|down}"; exit 64;;
esac