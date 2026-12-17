#!/usr/bin/env bash
# Build and publish Bounty (page + back end) to the Cloudflare Pages project "bounty"
# (https://bounty.brett-ai.com, also https://bounty-3xh.pages.dev).
#
# The dashboard's drag-and-drop upload stores _worker.js as a plain file and does not run it,
# so the back end has to be deployed through the API, the same way parts-bin/deploy.sh does.
# Needs: CLOUDFLARE_ACCOUNT_ID, and a token with Account > Cloudflare Pages > Edit
# (in Claude cloud sessions the proxy injects it; CLOUDFLARE_API_TOKEN can be a placeholder).
# The D1 binding (DB -> database "bounty") is already set on the project, so nothing else is needed.
set -euo pipefail
cd "$(dirname "$0")"
python3 build.py
if [ -z "${CLOUDFLARE_ACCOUNT_ID:-}" ]; then
  CLOUDFLARE_ACCOUNT_ID="$(curl -sS -H "Authorization: Bearer ${CLOUDFLARE_API_TOKEN:-proxy-injected}" https://api.cloudflare.com/client/v4/accounts \
    | python3 -c "import sys, json; r = json.load(sys.stdin).get('result') or []; print(r[0]['id'] if len(r) == 1 else '')")"
  [ -n "$CLOUDFLARE_ACCOUNT_ID" ] || { echo "Set CLOUDFLARE_ACCOUNT_ID (couldn't pick a single account from the token)"; exit 1; }
fi
curl -sS -X POST -H "Authorization: Bearer ${CLOUDFLARE_API_TOKEN:-proxy-injected}" \
  "https://api.cloudflare.com/client/v4/accounts/${CLOUDFLARE_ACCOUNT_ID}/pages/projects/bounty/deployments" \
  -F "manifest={}" -F "branch=main" \
  -F "_worker.js=@dist/_worker.js;filename=_worker.js;type=application/javascript+module" \
  | python3 -c "import sys, json; d = json.load(sys.stdin); r = d.get('result') or {}; print('deployed' if d.get('success') else 'failed', r.get('url', ''), [e.get('message') for e in d.get('errors', [])])"
echo "Check: curl -s https://bounty.brett-ai.com/api/config  -> {\"ok\":true,\"demo\":false}"
