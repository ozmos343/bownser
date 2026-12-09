#!/usr/bin/env bash
# merge-into-hub.sh — copy this bouncer project into the projects-hub source
# so it serves at casuconsulto.click/hardchats with /api/bouncer/* on the same
# project, no dns, no new subdomain. this only copies files locally; it does
# NOT deploy anything. after running it:
#   1. set the env vars from .env.example on the projects-hub vercel project
#      (settings -> environment variables): KV_REST_API_*, BOUNCER_API_TOKEN,
#      BOUNCER_UI_PASSCODE_HASH, BOUNCER_UI_SECRET.
#   2. redeploy the hub with the extended deploy set: index.html + assets/ +
#      how-i-use-ai/ + infra/ + hardchats/ + api/ + .vercel/ (the api/ and
#      hardchats/ dirs are new — the old deploy set without them 404s the ui).
#   3. verify live: /hardchats loads the login, /api/bouncer/status is 401
#      without a session, and a daemon ingest round-trips.
set -euo pipefail
HERE="$(cd "$(dirname "$0")/.." && pwd)"
HUB="$HOME/workspace/vercel-apps/projects-hub"
[ -d "$HUB" ] || { echo "hub source not found at $HUB"; exit 1; }
mkdir -p "$HUB/hardchats" "$HUB/api/bouncer"
# the whole hardchats dir, not a named file list: the old list (index +
# app + style only) silently left sw.js / manifest / icons stale in the
# hub after they changed in bownser. same for the api: the bouncer is
# one function (router.js) plus _-prefixed handler modules, so copy the
# whole dir — and delete the old per-route files and the push/ subdir
# from the hub first, or a renamed/removed handler keeps answering
# (and counting as a function) after it was deleted here.
rm -f "$HUB/api/bouncer/"{ack,auth,ingest,messages,outbox,send,status}.js
rm -rf "$HUB/api/bouncer/push"
cp "$HERE/hardchats/"* "$HUB/hardchats/"
cp "$HERE/api/bouncer/"*.js "$HUB/api/bouncer/"
echo "copied hardchats/ + api/bouncer/ into $HUB"
ls "$HUB/hardchats" "$HUB/api/bouncer"
