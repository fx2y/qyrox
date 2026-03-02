#!/usr/bin/env bash
# Canonical local env contract for qyrox commands/tutorial tracks.

# Intended to be sourced:
#   source scripts/env.local.sh

if [[ "${BASH_SOURCE[0]}" == "${0}" ]]; then
  echo "source this script: source scripts/env.local.sh" >&2
  exit 1
fi

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

_is_port_bound() {
  local port="$1"
  if command -v ss >/dev/null 2>&1; then
    ss -ltnH "( sport = :${port} )" 2>/dev/null | grep -q .
    return $?
  fi
  if command -v lsof >/dev/null 2>&1; then
    lsof -nP -iTCP:"${port}" -sTCP:LISTEN >/dev/null 2>&1
    return $?
  fi
  return 1
}

_db_container_host_port() {
  if ! command -v docker >/dev/null 2>&1; then
    return 1
  fi
  local mapped
  mapped="$(docker compose -f "${ROOT_DIR}/docker-compose.yml" port db 5432 2>/dev/null | head -n 1 || true)"
  if [[ -z "${mapped}" ]]; then
    return 1
  fi
  printf '%s' "${mapped##*:}"
}

_db_container_owns_port() {
  local port="$1"
  local mapped_port
  mapped_port="$(_db_container_host_port || true)"
  [[ -n "${mapped_port}" && "${mapped_port}" == "${port}" ]]
}

_pick_free_port() {
  local candidate
  for candidate in "$@"; do
    if ! _is_port_bound "${candidate}"; then
      printf '%s' "${candidate}"
      return 0
    fi
  done
  return 1
}

if [[ -f "${ROOT_DIR}/.env" ]]; then
  set -a
  # shellcheck disable=SC1091
  source "${ROOT_DIR}/.env"
  set +a
fi

requested_port="${POSTGRES_PORT:-5432}"
mapped_port="$(_db_container_host_port || true)"
if [[ -n "${mapped_port}" ]]; then
  if [[ "${mapped_port}" != "${requested_port}" ]]; then
    echo "env.local.sh: using existing docker compose db port ${mapped_port} (requested ${requested_port})" >&2
  fi
  export POSTGRES_PORT="${mapped_port}"
elif [[ "${QYROX_AUTO_POSTGRES_PORT:-1}" != "0" ]] && _is_port_bound "${requested_port}" && ! _db_container_owns_port "${requested_port}"; then
  fallback_port="$(_pick_free_port 55432 5433 5434 15432 25432 35432 || true)"
  if [[ -z "${fallback_port}" ]]; then
    echo "env.local.sh: POSTGRES_PORT=${requested_port} busy and no fallback port available" >&2
    return 1
  fi
  echo "env.local.sh: POSTGRES_PORT=${requested_port} busy; using ${fallback_port}" >&2
  export POSTGRES_PORT="${fallback_port}"
else
  export POSTGRES_PORT="${requested_port}"
fi

if [[ -n "${DATABASE_URL:-}" ]]; then
  export DATABASE_URL="${DATABASE_URL/localhost:5432/localhost:${POSTGRES_PORT}}"
else
  export DATABASE_URL="postgresql+asyncpg://postgres:postgres@localhost:${POSTGRES_PORT}/agent"
fi

if [[ -n "${DBOS_SYSTEM_DATABASE_URL:-}" ]]; then
  export DBOS_SYSTEM_DATABASE_URL="${DBOS_SYSTEM_DATABASE_URL/localhost:5432/localhost:${POSTGRES_PORT}}"
else
  export DBOS_SYSTEM_DATABASE_URL="postgresql://postgres:postgres@localhost:${POSTGRES_PORT}/dbos_sys"
fi
