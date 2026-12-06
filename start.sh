#!/usr/bin/env bash
set -Eeuo pipefail

project_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
backend_dir="$project_dir/backend"
frontend_dir="$project_dir/frontend"
certificates_dir="$project_dir/certificates"
env_file="$backend_dir/.env"
ca_bundle=''
backend_pid=''
frontend_pid=''

cleanup() {
    trap - EXIT INT TERM
    if [[ -n "$backend_pid" ]]; then
        kill "$backend_pid" 2>/dev/null || true
        wait "$backend_pid" 2>/dev/null || true
    fi
    if [[ -n "$frontend_pid" ]]; then
        kill "$frontend_pid" 2>/dev/null || true
        wait "$frontend_pid" 2>/dev/null || true
    fi
    if [[ -n "$ca_bundle" ]]; then
        rm -f -- "$ca_bundle"
    fi
}

trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

for program in uv npm; do
    if ! command -v "$program" >/dev/null 2>&1; then
        printf 'Не найдена команда %s. Установите её и запустите скрипт снова.\n' "$program" >&2
        exit 1
    fi
done

system_ca_bundle=''
for candidate in \
    /etc/ssl/certs/ca-certificates.crt \
    /etc/pki/tls/certs/ca-bundle.crt \
    /etc/ssl/ca-bundle.crt; do
    if [[ -r "$candidate" ]]; then
        system_ca_bundle="$candidate"
        break
    fi
done

if [[ -z "$system_ca_bundle" ]]; then
    printf 'Не найден системный набор доверенных сертификатов.\n' >&2
    exit 1
fi

certificates=(
    "$certificates_dir/Russian_Trusted_Root_CA.cer"
    "$certificates_dir/Russian_Trusted_Sub_CA.cer"
    "$certificates_dir/Russian_Trusted_Sub_CA_2024.cer"
)
for certificate in "${certificates[@]}"; do
    if [[ ! -r "$certificate" ]]; then
        printf 'Не найден сертификат: %s\n' "$certificate" >&2
        exit 1
    fi
done

ca_bundle="$(mktemp "${TMPDIR:-/tmp}/keep-invest-ca.XXXXXXXX")"
cat "$system_ca_bundle" > "$ca_bundle"
printf '\n' >> "$ca_bundle"
for certificate in "${certificates[@]}"; do
    cat "$certificate" >> "$ca_bundle"
    printf '\n' >> "$ca_bundle"
done

printf 'Устанавливаю зависимости backend...\n'
(cd "$backend_dir" && SSL_CERT_FILE="$ca_bundle" uv sync --locked)
rm -f -- "$ca_bundle"
ca_bundle=''

if [[ ! -x "$frontend_dir/node_modules/.bin/vite" ||
      "$frontend_dir/package.json" -nt "$frontend_dir/node_modules/.package-lock.json" ||
      "$frontend_dir/package-lock.json" -nt "$frontend_dir/node_modules/.package-lock.json" ]]; then
    printf 'Устанавливаю зависимости frontend...\n'
    (cd "$frontend_dir" && npm ci)
fi

printf 'Проверяю базу данных и применяю миграции...\n'
(cd "$backend_dir" && uv run --no-sync alembic upgrade head)

backend_command=(uv run --no-sync uvicorn)

if [[ -n "${TINVEST_TOKEN:-}" ]]; then
    printf 'Использую токен из окружения.\n'
elif [[ -f "$env_file" ]]; then
    printf 'Загружаю настройки backend из .env.\n'
    unset TINVEST_TOKEN
    backend_command=(uv run --no-sync --env-file "$env_file" uvicorn)
else
    if [[ ! -t 0 ]]; then
        printf 'Для ввода токена запустите скрипт в терминале.\n' >&2
        exit 1
    fi
    if ! read -rsp 'Введите токен T-Invest: ' TINVEST_TOKEN; then
        printf '\nНе удалось прочитать токен.\n' >&2
        exit 1
    fi
    printf '\n'
    if [[ -z "$TINVEST_TOKEN" ]]; then
        printf 'Токен не может быть пустым.\n' >&2
        exit 1
    fi
    export TINVEST_TOKEN
fi

(cd "$backend_dir" && exec "${backend_command[@]}" app.main:app --host 127.0.0.1 --port 8000) &
backend_pid=$!

(cd "$frontend_dir" && unset TINVEST_TOKEN && exec node_modules/.bin/vite --host 127.0.0.1 --port 5173 --strictPort) &
frontend_pid=$!

printf 'Откройте http://127.0.0.1:5173 (остановка: Ctrl+C).\n'
wait -n "$backend_pid" "$frontend_pid"
