# manifest — agent-projects/irc-bouncer

- **reads:** `.env` (local only), IRC network TLS/SASL streams, Vercel KV outbox (`GET /outbox`)
- **writes:** `logs/` NDJSON daily logs, `irc-bouncer.pid`, Vercel KV ingest (`POST /ingest`, `POST /ack`)
- **provides:** Bownser (`irc-bouncer`) — zero-dependency Python 3.11+ persistent IRC bouncer daemon + `web/` static client (`/hardchats`) and serverless API routes
- **needs:** Python 3.11+ stdlib, IRC server credentials, optional Vercel KV / Upstash Redis for `web/`
- **entry point:** `python main.py` (or `start-bouncer.bat` / `start-bouncer.vbs`)
- **tests:** `python -m unittest discover -s tests`
