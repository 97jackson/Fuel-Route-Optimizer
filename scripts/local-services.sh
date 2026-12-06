#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."
set -a
source .env
set +a

export POSTGRES_DB POSTGRES_USER POSTGRES_PASSWORD
: "${POSTGRES_DB:?Set POSTGRES_DB in .env}"
: "${POSTGRES_USER:?Set POSTGRES_USER in .env}"
: "${POSTGRES_PASSWORD:?Set POSTGRES_PASSWORD in .env}"
: "${POSTGRES_PORT:?Set POSTGRES_PORT in .env}"
: "${REDIS_URL:?Set REDIS_URL in .env}"

if [[ "${POSTGRES_HOST:-}" != 127.0.0.1 || ! "$POSTGRES_PORT" =~ ^[0-9]+$ ]]; then
    echo "Set POSTGRES_HOST to 127.0.0.1 and POSTGRES_PORT to a local port." >&2
    exit 1
fi
if [[ ! "$REDIS_URL" =~ ^redis://127\.0\.0\.1:([0-9]+)/0$ ]]; then
    echo "Use redis://127.0.0.1:<port>/0 for local services." >&2
    exit 1
fi
redis_port="${BASH_REMATCH[1]}"
state_dir="$PWD/.local"
pg_dir="$state_dir/postgres"
socket_dir="$state_dir/socket"

case "${1:-}" in
    start)
        mkdir -p "$socket_dir"
        chmod 700 "$state_dir" "$socket_dir"
        if [[ ! -f "$pg_dir/PG_VERSION" ]]; then
            initdb -D "$pg_dir" --auth-local=peer --auth-host=scram-sha-256 \
                --locale=C --encoding=UTF8
        fi
        if ! pg_ctl -D "$pg_dir" status >/dev/null; then
            pg_ctl -D "$pg_dir" -l "$state_dir/postgres.log" -w start \
                -o "-h 127.0.0.1 -p $POSTGRES_PORT -k '$socket_dir'"
        fi
        psql -X -h "$socket_dir" -p "$POSTGRES_PORT" -U "$(id -un)" -d postgres -v ON_ERROR_STOP=1 <<'SQL'
\getenv app_user POSTGRES_USER
\getenv app_password POSTGRES_PASSWORD
\getenv app_db POSTGRES_DB
SELECT format('CREATE ROLE %I LOGIN CREATEDB PASSWORD %L', :'app_user', :'app_password')
WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = :'app_user')
\gexec
SELECT format('CREATE DATABASE %I OWNER %I', :'app_db', :'app_user')
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = :'app_db')
\gexec
SQL
        if [[ ! -s "$state_dir/redis.pid" ]] || ! kill -0 "$(cat "$state_dir/redis.pid")" 2>/dev/null; then
            redis-server --bind 127.0.0.1 --port "$redis_port" \
                --save "" --appendonly no --maxmemory 128mb --maxmemory-policy allkeys-lru \
                --daemonize yes --dir "$state_dir" \
                --pidfile "$state_dir/redis.pid" --logfile "$state_dir/redis.log"
        fi
        redis-cli -h 127.0.0.1 -p "$redis_port" ping
        ;;
    stop)
        if [[ -s "$state_dir/redis.pid" ]] && kill -0 "$(cat "$state_dir/redis.pid")" 2>/dev/null; then
            redis_pid="$(redis-cli -h 127.0.0.1 -p "$redis_port" --raw INFO server |
                awk -F: '$1 == "process_id" { sub(/\r$/, "", $2); print $2 }')"
            if [[ "$redis_pid" == "$(cat "$state_dir/redis.pid")" ]]; then
                redis-cli -h 127.0.0.1 -p "$redis_port" shutdown
            fi
        fi
        if pg_ctl -D "$pg_dir" status >/dev/null 2>&1; then
            pg_ctl -D "$pg_dir" -w stop
        fi
        ;;
    *)
        echo "Usage: bash scripts/local-services.sh start|stop" >&2
        exit 2
        ;;
esac
