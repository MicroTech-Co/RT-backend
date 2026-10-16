#!/usr/bin/env bash
# RT Marketing backend — run the whole stack locally with Docker.
#
#   ./local.sh                  build + start everything (same as `up`)
#   ./local.sh up [--scan]      start (--scan also starts the ClamAV virus scanner)
#   ./local.sh down             stop the containers (data is kept)
#   ./local.sh restart          restart the containers
#   ./local.sh logs [service]   follow logs (web, worker, beat, db, redis, minio, clamav)
#   ./local.sh ps               container status
#   ./local.sh superuser        create an admin account
#   ./local.sh migrate          apply migrations
#   ./local.sh makemigrations   create migrations after model changes
#   ./local.sh manage <args>    any manage.py command (e.g. ./local.sh manage check)
#   ./local.sh shell            Django shell
#   ./local.sh bash             bash inside the web container
#   ./local.sh reset            DELETE all local data (database, files, cache) and start fresh

set -euo pipefail
cd "$(dirname "$0")"

APPS="accounts audit companies archive content portfolio"
COMPOSE=(docker compose)

green() { printf '\033[32m%s\033[0m\n' "$*"; }
yellow() { printf '\033[33m%s\033[0m\n' "$*"; }
red() { printf '\033[31m%s\033[0m\n' "$*" >&2; }

env_value() {
    grep -E "^$1=" .env 2>/dev/null | tail -n1 | cut -d= -f2- || true
}

ensure_docker() {
    if ! command -v docker >/dev/null 2>&1; then
        red "Docker is not installed."; exit 1
    fi
    if ! docker info >/dev/null 2>&1; then
        red "Docker is not running (or your user can't access it)."; exit 1
    fi
}

ensure_env() {
    if [ ! -f .env ]; then
        cp .env.example .env
        local secret
        secret=$(LC_ALL=C tr -dc 'A-Za-z0-9' </dev/urandom | head -c 64)
        sed -i "s|^SECRET_KEY=.*|SECRET_KEY=${secret}|" .env
        green "Created .env from .env.example (with a new SECRET_KEY)."
    fi
    # The API moved to port 8004.
    if grep -qE '^WEB_PORT=8001$' .env; then
        sed -i 's/^WEB_PORT=8001$/WEB_PORT=8004/' .env
        yellow "Updated WEB_PORT in .env: 8001 -> 8004."
    fi
    # Add keys introduced after the .env was created.
    [ -n "$(tail -c1 .env)" ] && echo >> .env
    while IFS= read -r line; do
        case "$line" in ''|\#*) continue ;; esac
        key="${line%%=*}"
        if ! grep -qE "^${key}=" .env; then
            echo "$line" >> .env
            yellow "Added missing setting to .env: ${key}"
        fi
    done < .env.example
}

needs_initial_migrations() {
    for app in $APPS; do
        if ! ls "apps/${app}/migrations/"0001_*.py >/dev/null 2>&1; then
            return 0
        fi
    done
    return 1
}

makemigrations() {
    "${COMPOSE[@]}" run --rm --no-deps -e RUN_MIGRATIONS=0 web python manage.py makemigrations $APPS
}

wait_for_api() {
    local port url
    port=$(env_value WEB_PORT); port=${port:-8004}
    url="http://localhost:${port}/api/health/"
    printf 'Waiting for the API'
    for _ in $(seq 1 90); do
        if curl -fsS "$url" >/dev/null 2>&1; then
            echo; return 0
        fi
        if [ "$("${COMPOSE[@]}" ps --status exited -q web 2>/dev/null)" != "" ]; then
            break
        fi
        printf '.'; sleep 2
    done
    echo
    red "The API did not start. Last logs:"
    "${COMPOSE[@]}" logs --tail=40 web || true
    yellow "Tip: if you see 'InconsistentMigrationHistory', the old database predates the custom User model — run ./local.sh reset"
    exit 1
}

print_urls() {
    local port minio_console
    port=$(env_value WEB_PORT); port=${port:-8004}
    minio_console=$(env_value MINIO_CONSOLE_PORT); minio_console=${minio_console:-9001}
    green "RT Marketing backend is running:"
    echo "  API            http://localhost:${port}/api/v1/"
    echo "  Public API     http://localhost:${port}/api/v1/public/home/"
    echo "  Swagger docs   http://localhost:${port}/api/docs/"
    echo "  Django admin   http://localhost:${port}/admin/"
    echo "  MinIO console  http://localhost:${minio_console}  (user: $(env_value S3_ACCESS_KEY))"
    echo
    echo "  Create an admin:  ./local.sh superuser"
    echo "  Follow logs:      ./local.sh logs web"
}

cmd_up() {
    if [ "${1:-}" = "--scan" ]; then
        export COMPOSE_PROFILES=scan CLAMAV_ENABLED=True
        yellow "ClamAV enabled (the first start downloads virus signatures, ~1-2 minutes)."
    fi
    ensure_docker
    ensure_env
    "${COMPOSE[@]}" build
    "${COMPOSE[@]}" up -d db redis minio
    if needs_initial_migrations; then
        yellow "First run: creating the initial migrations..."
        makemigrations
    fi
    "${COMPOSE[@]}" up -d
    wait_for_api
    print_urls
}

cmd="${1:-up}"
shift || true

case "$cmd" in
    up|start)        cmd_up "$@" ;;
    down|stop)       ensure_docker; "${COMPOSE[@]}" --profile scan down ;;
    restart)         ensure_docker; "${COMPOSE[@]}" restart; wait_for_api; print_urls ;;
    logs)            ensure_docker; "${COMPOSE[@]}" logs -f --tail=100 "$@" ;;
    ps|status)       ensure_docker; "${COMPOSE[@]}" --profile scan ps ;;
    superuser)       ensure_docker; "${COMPOSE[@]}" exec web python manage.py createsuperuser ;;
    migrate)         ensure_docker; "${COMPOSE[@]}" exec web python manage.py migrate ;;
    makemigrations)  ensure_docker; "${COMPOSE[@]}" exec web python manage.py makemigrations "$@" ;;
    manage)          ensure_docker; "${COMPOSE[@]}" exec web python manage.py "$@" ;;
    shell)           ensure_docker; "${COMPOSE[@]}" exec web python manage.py shell ;;
    bash)            ensure_docker; "${COMPOSE[@]}" exec web bash ;;
    reset)
        ensure_docker
        red "This deletes the local database, uploaded files and cache."
        read -r -p "Type 'yes' to continue: " answer
        [ "$answer" = "yes" ] || { echo "Cancelled."; exit 0; }
        "${COMPOSE[@]}" --profile scan down -v
        cmd_up "$@"
        ;;
    -h|--help|help)  sed -n '2,17p' "$0" | sed 's/^# \{0,1\}//' ;;
    *)               red "Unknown command: $cmd"; sed -n '2,17p' "$0" | sed 's/^# \{0,1\}//'; exit 1 ;;
esac
