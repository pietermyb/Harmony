#!/usr/bin/env bash
set -euo pipefail

COMPOSE_CMD="docker compose"
if command -v podman-compose &>/dev/null; then
  COMPOSE_CMD="podman-compose"
fi

echo "Stopping services..."
$COMPOSE_CMD down

echo "Removing database volume..."
$COMPOSE_CMD down -v --remove-orphans 2>/dev/null || true
docker volume rm "$(basename "$PWD")_pgdata" 2>/dev/null || true

echo "Restarting services..."
$COMPOSE_CMD up -d

echo "Database reset complete."
