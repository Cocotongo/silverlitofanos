#!/usr/bin/env bash
# Respaldo de la base PostgreSQL del servidor Docker en ./datos/respaldos (guarda los últimos 14).
# Para cron, una vez al día:
#   15 3 * * * /ruta/a/silverlitofanos/tools/respaldar_bd.sh >> $HOME/silver-respaldo.log 2>&1
# Restaurar:  gunzip -c datos/respaldos/silver-AAAAMMDD-HHMM.sql.gz | docker compose exec -T db psql -U silver silver
set -euo pipefail
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO"
mkdir -p datos/respaldos
archivo="datos/respaldos/silver-$(date +%Y%m%d-%H%M).sql.gz"
docker compose exec -T db pg_dump -U silver --clean --if-exists silver | gzip > "$archivo"
ls -1t datos/respaldos/silver-*.sql.gz | tail -n +15 | xargs -r rm --
echo "$(date '+%F %T') respaldo: $archivo"
