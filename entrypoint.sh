#!/bin/sh
# Запуск контейнера web: ждём PostgreSQL, применяем миграции, собираем статику,
# загружаем демо-данные (42 книги и обложки) и стартуем Gunicorn.
set -eu

DB_HOST="${DB_HOST:-db}"
DB_PORT="${DB_PORT:-5432}"
WAIT_SECONDS="${DB_WAIT_SECONDS:-60}"

if [ "${DB_ENGINE:-postgres}" = "postgres" ]; then
  echo "[entrypoint] Ожидание PostgreSQL на ${DB_HOST}:${DB_PORT} (до ${WAIT_SECONDS} с)..."
  python - <<'PY'
import os, socket, sys, time

host, port = os.environ.get("DB_HOST", "db"), int(os.environ.get("DB_PORT", "5432"))
deadline = time.time() + int(os.environ.get("DB_WAIT_SECONDS", "60"))
while True:
    try:
        socket.create_connection((host, port), timeout=2).close()
        break
    except OSError:
        if time.time() > deadline:
            print(f"[entrypoint] PostgreSQL {host}:{port} не отвечает", file=sys.stderr)
            sys.exit(1)
        time.sleep(1)
print("[entrypoint] PostgreSQL принимает соединения")
PY
fi

echo "[entrypoint] Миграции"
python manage.py migrate --noinput

echo "[entrypoint] Сборка статики"
python manage.py collectstatic --noinput

if [ "${RUN_SEED:-1}" = "1" ]; then
  echo "[entrypoint] Демо-данные и обложки (команда идемпотентна: повторный запуск ничего не дублирует)"
  python manage.py seed_demo --password "${SEED_PASSWORD:-Demo12345!}"
fi

# Если передана своя команда (например, `docker compose run web python manage.py shell`), выполняем её
case "${1:-gunicorn}" in
  gunicorn)
    shift || true
    echo "[entrypoint] Запуск Gunicorn"
    exec gunicorn core.wsgi:application \
      --bind 0.0.0.0:8000 \
      --workers "${GUNICORN_WORKERS:-3}" \
      --timeout "${GUNICORN_TIMEOUT:-60}" \
      --access-logfile - \
      --error-logfile - \
      "$@"
    ;;
  *)
    exec "$@"
    ;;
esac
