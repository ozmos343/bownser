"""
HTTP API client for Vercel KV-backed sync routes:
- POST /ingest : Flush inbound event batch
- GET /outbox  : Poll outbound messages
- POST /ack    : Acknowledge processed message IDs
"""

import asyncio
from dataclasses import dataclass
import json
import logging
from typing import Any, Dict, List, Optional
import urllib.error
import urllib.parse
import urllib.request

logger = logging.getLogger("bouncer.http")


class BouncerApiClient:
    """
    Non-blocking async HTTP client using standard library urllib executed in worker threads.
    Zero external dependencies required.
    """

    def __init__(self, api_base: str, api_token: str, timeout_sec: float = 8.0):
        self.api_base = api_base.rstrip("/")
        self.api_token = api_token.strip()
        self.timeout_sec = timeout_sec

    def _build_request(
        self, endpoint: str, method: str = "GET", payload: Optional[Any] = None
    ) -> urllib.request.Request:
        url = f"{self.api_base}/{endpoint.lstrip('/')}"
        data = None
        headers = {
            "User-Agent": "irc-bouncer-daemon/1.0",
            "Accept": "application/json",
        }
        if self.api_token:
            headers["Authorization"] = f"Bearer {self.api_token}"

        if payload is not None:
            data = json.dumps(payload).encode("utf-8")
            headers["Content-Type"] = "application/json"

        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        return req

    def _sync_request(
        self, endpoint: str, method: str = "GET", payload: Optional[Any] = None
    ) -> Any:
        req = self._build_request(endpoint, method, payload)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout_sec) as resp:
                status = resp.status
                body = resp.read().decode("utf-8")
                if not body:
                    return None
                try:
                    return json.loads(body)
                except json.JSONDecodeError:
                    return {"raw": body, "status": status}
        except urllib.error.HTTPError as he:
            err_body = he.read().decode("utf-8", errors="replace")
            logger.warning(
                "HTTP %d on %s %s: %s", he.code, method, endpoint, err_body[:200]
            )
            raise
        except urllib.error.URLError as ue:
            logger.warning("Network error on %s %s: %s", method, endpoint, ue.reason)
            raise

    async def ingest(self, events: List[Dict[str, Any]], users: Optional[Dict[str, Any]] = None, status: Optional[Dict[str, Any]] = None) -> bool:
        """
        Post a batch of IRC events to /ingest, optionally with a
        channel-membership snapshot ({channel: [{nick, modes, prefix}]})
        and/or a status object ({nick, server}).
        A users-only call (no events) is a real post, not a no-op:
        that is how a membership change in a quiet channel reaches
        the api. Same for a status-only call: that is the heartbeat —
        the daemon's proof of life in a quiet channel, where no chat
        traffic would otherwise trigger an ingest and the ui pill
        would go stale and then offline while the daemon is fine.
        Returns True on success, False otherwise.
        """
        if not events and users is None and status is None:
            return True

        # Wrap in payload envelope
        payload: Dict[str, Any] = {"events": events}
        if users is not None:
            payload["users"] = users
        if status is not None:
            payload["status"] = status
        try:
            await asyncio.to_thread(self._sync_request, "ingest", "POST", payload)
            logger.debug(
                "Successfully ingested %d events%s",
                len(events),
                f" + users for {len(users)} channels" if users is not None else "",
            )
            return True
        except Exception as exc:
            logger.error("Failed to post /ingest (%d events): %s", len(events), exc)
            return False

    async def get_outbox(self) -> List[Dict[str, Any]]:
        """
        Poll /outbox for outbound messages queued by web clients.
        Returns a list of message dicts: [{ id, channel, text, kind, ... }]
        """
        try:
            res = await asyncio.to_thread(self._sync_request, "outbox", "GET")
            if res is None:
                return []
            if isinstance(res, list):
                return res
            if isinstance(res, dict):
                # Check known envelope keys
                for key in ("messages", "outbox", "items", "data"):
                    if key in res and isinstance(res[key], list):
                        return res[key]
            logger.warning("Unexpected response format from /outbox: %s", res)
            return []
        except Exception as exc:
            logger.error("Failed to poll /outbox: %s", exc)
            return []

    async def ack(self, ids: List[str]) -> bool:
        """
        Acknowledge processed message IDs via POST /ack.
        Returns True on success, False otherwise.
        """
        if not ids:
            return True

        payload = {"ids": ids}
        try:
            await asyncio.to_thread(self._sync_request, "ack", "POST", payload)
            logger.debug("Successfully acked %d message IDs", len(ids))
            return True
        except Exception as exc:
            logger.error("Failed to post /ack for ids %s: %s", ids, exc)
            return False
