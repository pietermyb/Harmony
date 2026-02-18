#!/usr/bin/env bash
# End-to-end integration test runner for the Knowledge Vault.
#
# Usage:
#   ./scripts/test-e2e.sh              # run against already-running stack
#   ./scripts/test-e2e.sh --start      # start stack, run tests, stop stack
#
# Compatible with both Docker Compose and Podman Compose.
set -euo pipefail

cd "$(dirname "$0")/.."

COMPOSE_CMD="docker compose"
if command -v podman-compose &>/dev/null && ! command -v docker &>/dev/null; then
  COMPOSE_CMD="podman-compose"
fi

BASE_URL="${BASE_URL:-http://localhost:8001}"
START_STACK=false

for arg in "$@"; do
  case "$arg" in
    --start) START_STACK=true ;;
  esac
done

cleanup() {
  if [ "$START_STACK" = true ]; then
    echo "==> Stopping services..."
    $COMPOSE_CMD down --remove-orphans 2>/dev/null || true
  fi
}

if [ "$START_STACK" = true ]; then
  trap cleanup EXIT
  echo "==> Starting services..."
  $COMPOSE_CMD up -d --build
fi

echo "==> Waiting for backend to be ready at $BASE_URL..."
MAX_WAIT=120
WAITED=0
until curl -sf "$BASE_URL/api/health" >/dev/null 2>&1; do
  if [ $WAITED -ge $MAX_WAIT ]; then
    echo "ERROR: Backend did not become ready within ${MAX_WAIT}s" >&2
    echo "       Check logs: $COMPOSE_CMD logs backend" >&2
    exit 1
  fi
  sleep 2
  WAITED=$((WAITED + 2))
  echo "  waiting... (${WAITED}s)"
done
echo "==> Backend ready."

echo "==> Running E2E tests..."
export BASE_URL

if command -v pytest &>/dev/null; then
  pytest tests/e2e/ -v --tb=short "$@"
elif command -v python3 &>/dev/null; then
  python3 -m pytest tests/e2e/ -v --tb=short
else
  echo "ERROR: pytest not found. Install with: pip install pytest requests" >&2
  exit 1
fi

echo "==> E2E tests passed."
