#!/bin/sh
set -e

# Only the API container prepares the database and storage (worker / beat skip it).
if [ "${RUN_MIGRATIONS:-1}" = "1" ]; then
    python manage.py migrate --noinput
    python manage.py collectstatic --noinput
    python manage.py setup_storage
fi

exec "$@"
