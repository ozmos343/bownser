# irc-bouncer — index

Zero-dependency Python 3.11+ persistent IRC bouncer daemon (`Bownser`) paired with a Vercel KV-backed web frontend (`web/`). Active Git repo lives at `C:\projects\irc-bouncer` (`ozmos343/bownser`).

## key files & directories
- `main.py`, `bouncer/` — persistent IRC bouncer daemon, reconnect loop, and rate-limited outbox
- `web/` — static `/hardchats` client and `/api/bouncer/*` serverless routes
- `tests/` — Python unit test suite
- `*.bat`, `*.ps1`, `*.vbs` — Windows start, stop, status, and autorun helpers
- `Dockerfile`, `docker-compose.yml`, `pyproject.toml` — container & package metadata
- `manifest.md`, `README.md` — Ozmos Project Complex registration & usage docs
