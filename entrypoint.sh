#!/bin/sh
set -e

echo ">> Aguardando banco de dados..."
python - <<'PY'
import os, time, psycopg
for _ in range(60):
    try:
        psycopg.connect(
            dbname=os.environ["POSTGRES_DB"], user=os.environ["POSTGRES_USER"],
            password=os.environ["POSTGRES_PASSWORD"], host=os.environ["POSTGRES_HOST"],
            port=os.environ.get("POSTGRES_PORT", "5432"),
        ).close()
        break
    except Exception:
        time.sleep(1)
else:
    raise SystemExit("Banco de dados indisponível")
PY

# Os arquivos da biblioteca são criados com o SEU usuário (PUID/PGID), não como root,
# para continuar podendo renomear/apagar pelo Finder/SMB.
PUID="${PUID:-1000}"
PGID="${PGID:-1000}"
if [ "$(id -u)" = "0" ]; then
    AS_USER="setpriv --reuid=$PUID --regid=$PGID --clear-groups"
else
    AS_USER=""
fi

# Tudo fica dentro da biblioteca: auxiliares em .reelvault/ e exclusões em .lixeira/
$AS_USER mkdir -p /app/media/.reelvault/tmp /app/media/.lixeira

# O worker reutiliza a imagem, mas quem migra/coleta estáticos é o container web
if [ "$SKIP_SETUP" = "1" ]; then
    exec $AS_USER "$@"
fi

# Mídia de versões antigas (gravada como root) precisa ser movível pelo seu usuário
if [ -n "$AS_USER" ] && [ -d /app/legacy_media ]; then
    chown -R "$PUID:$PGID" /app/legacy_media 2>/dev/null || true
fi

$AS_USER python manage.py migrate --noinput
$AS_USER python manage.py collectstatic --noinput -v 0
$AS_USER python manage.py migrate_to_library

if [ -n "$DJANGO_SUPERUSER_USERNAME" ] && [ -n "$DJANGO_SUPERUSER_PASSWORD" ]; then
    $AS_USER python manage.py createsuperuser --noinput >/dev/null 2>&1 \
        && echo ">> Superusuário '$DJANGO_SUPERUSER_USERNAME' criado" \
        || echo ">> Superusuário já existe"
fi

exec $AS_USER "$@"
