#!/usr/bin/env bash
# Reset the Knowledge Vault database — drops the pgdata volume and restarts.
# Compatible with both Docker Compose and Podman Compose.
set -euo pipefail

cd "$(dirname "$0")/.."

COMPOSE_CMD="docker compose"
if command -v podman-compose &>/dev/null && ! command -v docker &>/dev/null; then
  COMPOSE_CMD="podman-compose"
fi

echo "==> Stopping services..."
$COMPOSE_CMD down

echo "==> Removing database volume..."
$COMPOSE_CMD down -v --remove-orphans 2>/dev/null || true

echo "==> Restarting services..."
$COMPOSE_CMD up -d

echo "==> Database reset complete. Services restarting."
echo "    Wait ~30s for the backend to initialise and seed vaults."
