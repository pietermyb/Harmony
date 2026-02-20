#!/usr/bin/env bash
# Trigger re-indexing via the Knowledge Vault API.
#
# Usage:
#   ./scripts/reindex.sh                  # index all enabled git vaults
#   ./scripts/reindex.sh my-vault          # index a specific vault by name
#
# Compatible with both Docker Compose and Podman Compose.
set -euo pipefail

BASE_URL="${BASE_URL:-http://localhost:8001}"
VAULT_NAME="${1:-}"

# Check backend is reachable
if ! curl -sf "$BASE_URL/api/health" >/dev/null 2>&1; then
  echo "ERROR: Backend not reachable at $BASE_URL" >&2
  echo "       Make sure services are running: docker compose up -d" >&2
  exit 1
fi

if [ -n "$VAULT_NAME" ]; then
  VAULT_ID=$(curl -sf "$BASE_URL/api/vaults" | python3 -c "
import json, sys
vaults = json.load(sys.stdin)
for v in vaults:
    if v['name'] == '$VAULT_NAME':
        print(v['id'])
        sys.exit(0)
print('', file=sys.stderr)
sys.exit(1)
" 2>/dev/null) || {
    echo "ERROR: Vault '$VAULT_NAME' not found." >&2
    echo "Available vaults:" >&2
    curl -sf "$BASE_URL/api/vaults" | python3 -c "
import json, sys
for v in json.load(sys.stdin):
    print(f\"  - {v['name']} ({v['id']})\", file=sys.stderr)
"
    exit 1
  }

  echo "Triggering reindex for vault: $VAULT_NAME ($VAULT_ID)"
  curl -sf -X POST "$BASE_URL/api/vaults/$VAULT_ID/index" | python3 -m json.tool
else
  echo "Triggering reindex for all enabled git vaults..."
  curl -sf "$BASE_URL/api/vaults?enabled_only=true" | python3 -c "
import json, sys, subprocess
vaults = json.load(sys.stdin)
git_vaults = [v for v in vaults if v['source_type'] == 'git']
if not git_vaults:
    print('No enabled git vaults found.')
    sys.exit(0)
for v in git_vaults:
    print(f\"Indexing vault: {v['name']} ({v['id']})\")
    result = subprocess.run(
        ['curl', '-sf', '-X', 'POST', '$BASE_URL/api/vaults/' + v['id'] + '/index'],
        capture_output=True, text=True
    )
    if result.returncode == 0:
        print(f\"  -> Started\")
    else:
        print(f\"  -> Failed: {result.stderr.strip()}\")
"
fi
