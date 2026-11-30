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

mkdir -p /app/media/uploads /app/media/covers /app/media/converted /app/media/.tmp

# O worker reutiliza a imagem, mas quem migra/coleta estáticos é o container web
if [ "$SKIP_SETUP" = "1" ]; then
    exec "$@"
fi

python manage.py migrate --noinput
python manage.py collectstatic --noinput

if [ -n "$DJANGO_SUPERUSER_USERNAME" ] && [ -n "$DJANGO_SUPERUSER_PASSWORD" ]; then
    python manage.py createsuperuser --noinput >/dev/null 2>&1 \
        && echo ">> Superusuário '$DJANGO_SUPERUSER_USERNAME' criado" \
        || echo ">> Superusuário já existe"
fi

exec "$@"
