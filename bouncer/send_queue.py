"""
Rate-limited outbound send queue for IRC bouncer.
Handles pacing to prevent IRC 'Excess Flood' disconnects, sanitizes lines
against command injection, and splits multi-line messages safely.
"""

import asyncio
from dataclasses import dataclass, field
import logging
import time
from typing import Any, Callable, Coroutine, List, Optional

logger = logging.getLogger("bouncer.send_queue")


@dataclass
class OutboundMessage:
    id: str
    channel: str
    text: str
    kind: str = "privmsg"  # privmsg, action, join, part, raw
    ts: Optional[float] = None
    extra: dict = field(default_factory=dict)


def sanitize_and_split(text: str) -> List[str]:
    """
    Split text by CR/LF to prevent raw command injection.
    Strip trailing/leading CR/LF and null bytes from each line.
    Empty lines are skipped.
    """
    if not text:
        return []
    # Replace CRLF and CR with LF
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = normalized.split("\n")
    sanitized = []
    for line in lines:
        cleaned = line.replace("\0", "").strip()
        if cleaned:
            sanitized.append(cleaned)
    return sanitized


def format_irc_command(kind: str, channel: str, text: str) -> List[str]:
    """
    Format message into IRC command line(s).
    Returns a list of raw IRC protocol lines (without CRLF).
    """
    kind = (kind or "privmsg").lower().strip()
    channel = (channel or "").strip()

    if kind == "raw":
        lines = sanitize_and_split(text)
        return lines

    if kind == "join":
        # Target channels can be comma-separated or single
        target = channel or text
        targets = [c.strip() for c in target.split(",") if c.strip()]
        return [f"JOIN {c}" for c in targets if c]

    if kind == "part":
        target = channel
        reason = text.strip() if text else ""
        if reason:
            return [f"PART {target} :{reason}"]
        return [f"PART {target}"]

    if kind == "action":
        lines = sanitize_and_split(text)
        return [f"PRIVMSG {channel} :\x01ACTION {line}\x01" for line in lines]

    # Default: privmsg
    lines = sanitize_and_split(text)
    return [f"PRIVMSG {channel} :{line}" for line in lines]


class SendQueue:
    """
    Async send queue that rate-limits outbound IRC traffic to respect IRC_SEND_DELAY_MS.
    Tracks processed message IDs for acknowledgment.
    """

    def __init__(
        self,
        send_fn: Callable[[str], Coroutine[Any, Any, None]],
        delay_ms: int = 700,
        on_ack: Optional[Callable[[List[str]], Coroutine[Any, Any, None]]] = None,
        on_echo: Optional[Callable[[OutboundMessage, str], Coroutine[Any, Any, None]]] = None,
    ):
        self.send_fn = send_fn
        self.delay_sec = max(0.001, delay_ms / 1000.0)
        self.on_ack = on_ack
        self.on_echo = on_echo
        self._queue: asyncio.Queue[tuple[OutboundMessage, List[str]]] = asyncio.Queue()
        self._worker_task: Optional[asyncio.Task] = None
        self._running = False
        self._last_send_time = 0.0

    def start(self):
        if not self._running:
            self._running = True
            self._worker_task = asyncio.create_task(self._process_queue())
            logger.info("SendQueue started with delay %.2fs", self.delay_sec)

    async def stop(self):
        self._running = False
        if self._worker_task and not self._worker_task.done():
            self._worker_task.cancel()
            try:
                await self._worker_task
            except asyncio.CancelledError:
                pass
        logger.info("SendQueue stopped")

    def enqueue(self, msg: OutboundMessage):
        """Enqueue an OutboundMessage, decomposing it into safe IRC lines."""
        lines = format_irc_command(msg.kind, msg.channel, msg.text)
        if not lines:
            # Nothing to send, but mark acknowledged if needed
            if msg.id and self.on_ack:
                asyncio.create_task(self.on_ack([msg.id]))
            return
        self._queue.put_nowait((msg, lines))

    def enqueue_many(self, messages: List[OutboundMessage]):
        for msg in messages:
            self.enqueue(msg)

    @property
    def pending_count(self) -> int:
        return self._queue.qsize()

    async def _process_queue(self):
        while self._running:
            try:
                msg, lines = await self._queue.get()
                sent_ok = True

                for line in lines:
                    # Enforce delay between consecutive sends
                    elapsed = time.monotonic() - self._last_send_time
                    if elapsed < self.delay_sec:
                        await asyncio.sleep(self.delay_sec - elapsed)

                    try:
                        await self.send_fn(line)
                        self._last_send_time = time.monotonic()
                        if self.on_echo:
                            try:
                                await self.on_echo(msg, line)
                            except Exception as echo_err:
                                logger.debug("Echo handler error: %s", echo_err)
                    except Exception as exc:
                        logger.error("Failed to send line '%s': %s", line, exc)
                        sent_ok = False
                        break

                self._queue.task_done()

                # If all lines for this message were sent, ack the message ID
                if sent_ok and msg.id and self.on_ack:
                    try:
                        await self.on_ack([msg.id])
                    except Exception as ack_err:
                        logger.error("Error triggering ack for %s: %s", msg.id, ack_err)

            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.exception("Unexpected error in SendQueue worker: %s", e)
                await asyncio.sleep(0.5)
