#!/usr/bin/env bash
set -euo pipefail

BASE_URL="${BASE_URL:-http://localhost:8000}"
VAULT_NAME="${1:-}"

if [ -n "$VAULT_NAME" ]; then
  VAULT_ID=$(curl -s "$BASE_URL/api/vaults" | python3 -c "
import json, sys
vaults = json.load(sys.stdin)
for v in vaults:
    if v['name'] == '$VAULT_NAME':
        print(v['id'])
        break
else:
    print('NOT_FOUND', file=sys.stderr)
    sys.exit(1)
")
  echo "Triggering reindex for vault: $VAULT_NAME ($VAULT_ID)"
  curl -s -X POST "$BASE_URL/api/vaults/$VAULT_ID/index" | python3 -m json.tool
else
  echo "Triggering reindex for all enabled vaults..."
  curl -s "$BASE_URL/api/vaults?enabled_only=true" | python3 -c "
import json, sys, subprocess
vaults = json.load(sys.stdin)
for v in vaults:
    if v['source_type'] == 'git':
        print(f\"Indexing vault: {v['name']} ({v['id']})\")
        subprocess.run(['curl', '-s', '-X', 'POST', '$BASE_URL/api/vaults/' + v['id'] + '/index'])
        print()
"
fi
