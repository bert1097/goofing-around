#!/usr/bin/env bash
# Publish the map to Cloudflare Pages (project "raleigh-live" -> https://raleigh-live.pages.dev). Runs the tests first.
# The page and feeds go up as one bundled Worker in a single API call, because the usual asset upload needs a separate key
# (same approach as parts-bin/deploy.sh). The building tiles are read from this public repo through jsDelivr, pinned to the
# last commit that changed them, so push new tiles before deploying, and keep the repo public.
# Needs a token with Account > Cloudflare Pages > Edit (in Claude cloud sessions the proxy injects it).
set -euo pipefail
cd "$(dirname "$0")"
auth="Authorization: Bearer ${CLOUDFLARE_API_TOKEN:-proxy-injected}" api=https://api.cloudflare.com/client/v4
if [ -z "${CLOUDFLARE_ACCOUNT_ID:-}" ]; then
  CLOUDFLARE_ACCOUNT_ID="$(curl -sS -H "$auth" $api/accounts | python3 -c "import sys, json; r = json.load(sys.stdin).get('result') or []; print(r[0]['id'] if len(r) == 1 else '')")"
  [ -n "$CLOUDFLARE_ACCOUNT_ID" ] || { echo "Set CLOUDFLARE_ACCOUNT_ID (couldn't pick a single account from the token)"; exit 1; }
fi
[ -z "$(git status --porcelain -- public/tiles)" ] || { echo "Commit and push the new building tiles first"; exit 1; }
sha="$(git log -1 --format=%H -- public/tiles)"
npm test --silent >/dev/null || { echo "Tests failed; not publishing"; exit 1; }
out="$(mktemp -d)"; trap 'rm -rf "$out"' EXIT
node tools/bundle.mjs "$out/_worker.js" "https://cdn.jsdelivr.net/gh/bert1097/goofing-around@$sha/raleigh-live/public/tiles/b/"
[ "${1:-}" != "--dry-run" ] || { cp "$out/_worker.js" "${2:?where to put the bundle}"; exit 0; }
curl -sS -X POST -H "$auth" "$api/accounts/$CLOUDFLARE_ACCOUNT_ID/pages/projects/raleigh-live/deployments" \
  -F "manifest={}" -F "branch=main" -F "_worker.js=@$out/_worker.js;filename=_worker.js;type=application/javascript+module" \
  | python3 -c "import sys, json; d = json.load(sys.stdin); r = d.get('result') or {}; print('deployed' if d.get('success') else 'failed', r.get('url', ''), [e.get('message') for e in d.get('errors', [])]); sys.exit(not d.get('success'))"
