"""
Asynchronous IRC client and protocol parser.
Supports TLS with SNI, SASL PLAIN authentication, automatic PING/PONG,
channel joining, and structured event dispatching.
"""

import asyncio
import base64
from dataclasses import dataclass, field
import logging
import random
import re
import ssl
import time
from typing import Any, Callable, Coroutine, Dict, List, Optional
import uuid

logger = logging.getLogger("bouncer.irc")


@dataclass
class IrcEvent:
    id: str
    ts: float
    type: str  # privmsg, notice, action, join, part, quit, nick, topic, mode, kick, names, names_end, raw
    channel: str
    nick: str
    target: str
    text: str
    raw: str = ""
    extra: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        out: Dict[str, Any] = {
            "id": self.id,
            "ts": self.ts,
            "type": self.type,
            "channel": self.channel,
            "nick": self.nick,
            "target": self.target,
            "text": self.text,
        }
        # extra carries structured detail the flat fields can't: the
        # NAMES list on a 353, the kick victim on a KICK. empty when
        # there is nothing to carry, so ordinary events keep their
        # old shape exactly.
        if self.extra:
            out["extra"] = self.extra
        return out


def parse_irc_line(line: str) -> Optional[IrcEvent]:
    """
    Parse a raw IRC protocol line into a structured IrcEvent.
    """
    line = line.rstrip("\r\n")
    if not line:
        return None

    raw_copy = line
    prefix = ""
    if line.startswith(":"):
        parts = line[1:].split(" ", 1)
        prefix = parts[0]
        line = parts[1] if len(parts) > 1 else ""

    # Parse command and parameters
    trailing = ""
    if " :" in line:
        line, trailing = line.split(" :", 1)
        params = line.split()
        params.append(trailing)
    else:
        params = line.split()

    if not params:
        return None

    command = params[0].upper()
    args = params[1:]

    # Parse nick from prefix (nick!user@host)
    nick = ""
    if prefix:
        if "!" in prefix:
            nick = prefix.split("!", 1)[0]
        elif "@" in prefix:
            nick = prefix.split("@", 1)[0]
        else:
            nick = prefix

    now = time.time()
    event_id = str(uuid.uuid4())

    # Dispatch by command
    if command == "PRIVMSG" and len(args) >= 2:
        target = args[0]
        text = args[1]
        is_channel = target.startswith(("#", "&", "!", "+"))
        channel = target if is_channel else ""

        # Check for CTCP ACTION (\x01ACTION text\x01)
        if text.startswith("\x01ACTION ") and text.endswith("\x01"):
            action_text = text[8:-1]
            return IrcEvent(
                id=event_id,
                ts=now,
                type="action",
                channel=channel,
                nick=nick,
                target=target,
                text=action_text,
                raw=raw_copy,
            )

        return IrcEvent(
            id=event_id,
            ts=now,
            type="privmsg",
            channel=channel,
            nick=nick,
            target=target,
            text=text,
            raw=raw_copy,
        )

    elif command == "NOTICE" and len(args) >= 2:
        target = args[0]
        text = args[1]
        channel = target if target.startswith(("#", "&", "!", "+")) else ""
        return IrcEvent(
            id=event_id,
            ts=now,
            type="notice",
            channel=channel,
            nick=nick,
            target=target,
            text=text,
            raw=raw_copy,
        )

    elif command == "JOIN" and len(args) >= 1:
        channel = args[0].lstrip(":")
        return IrcEvent(
            id=event_id,
            ts=now,
            type="join",
            channel=channel,
            nick=nick,
            target=channel,
            text="",
            raw=raw_copy,
        )

    elif command == "PART" and len(args) >= 1:
        channel = args[0]
        reason = args[1] if len(args) > 1 else ""
        return IrcEvent(
            id=event_id,
            ts=now,
            type="part",
            channel=channel,
            nick=nick,
            target=channel,
            text=reason,
            raw=raw_copy,
        )

    elif command == "QUIT":
        reason = args[0] if args else ""
        return IrcEvent(
            id=event_id,
            ts=now,
            type="quit",
            channel="",
            nick=nick,
            target="",
            text=reason,
            raw=raw_copy,
        )

    elif command == "NICK" and len(args) >= 1:
        new_nick = args[0]
        return IrcEvent(
            id=event_id,
            ts=now,
            type="nick",
            channel="",
            nick=nick,
            target=new_nick,
            text=new_nick,
            raw=raw_copy,
        )

    elif command == "TOPIC" and len(args) >= 2:
        channel = args[0]
        topic_text = args[1]
        return IrcEvent(
            id=event_id,
            ts=now,
            type="topic",
            channel=channel,
            nick=nick,
            target=channel,
            text=topic_text,
            raw=raw_copy,
        )

    elif command == "332" and len(args) >= 3:
        # RPL_TOPIC : <nick> <channel> :<topic>
        channel = args[1]
        topic_text = args[2]
        return IrcEvent(
            id=event_id,
            ts=now,
            type="topic",
            channel=channel,
            nick=nick,
            target=channel,
            text=topic_text,
            raw=raw_copy,
        )

    elif command == "MODE" and len(args) >= 2:
        channel = args[0]
        mode_str = " ".join(args[1:])
        return IrcEvent(
            id=event_id,
            ts=now,
            type="mode",
            channel=channel,
            nick=nick,
            target=channel,
            text=mode_str,
            raw=raw_copy,
        )

    elif command == "KICK" and len(args) >= 2:
        channel = args[0]
        victim = args[1]
        reason = args[2] if len(args) > 2 else ""
        return IrcEvent(
            id=event_id,
            ts=now,
            type="kick",
            channel=channel,
            nick=nick,
            target=victim,
            text=reason,
            raw=raw_copy,
            extra={"victim": victim},
        )

    elif command == "353" and len(args) >= 4:
        # RPL_NAMREPLY: <mynick> <symbol> <channel> :<names>
        # names are space-separated, each optionally prefixed with
        # mode chars, e.g. '@alice +bob ~carol'. the names list is
        # staged by the channel state and only committed on 366, so
        # a multi-message reply never shows a half-built list.
        channel = args[2]
        names = args[3].split() if args[3] else []
        return IrcEvent(
            id=event_id,
            ts=now,
            type="names",
            channel=channel,
            nick="",
            target=channel,
            text="",
            raw=raw_copy,
            extra={"names": names},
        )

    elif command == "366" and len(args) >= 2:
        # RPL_ENDOFNAMES: <mynick> <channel> :End of /NAMES list
        channel = args[1]
        return IrcEvent(
            id=event_id,
            ts=now,
            type="names_end",
            channel=channel,
            nick="",
            target=channel,
            text="",
            raw=raw_copy,
        )

    return None


class IrcClient:
    """
    Resilient Async IRC connection client.
    Handles socket lifecycle, SASL PLAIN, PING/PONG, channel joins,
    and event callback streaming.
    """

    def __init__(
        self,
        server: str,
        port: int = 6697,
        tls: bool = True,
        nick: str = "bouncer_bot",
        user: str = "bouncer",
        realname: str = "IRC Bouncer Daemon",
        channels: Optional[List[str]] = None,
        sasl_user: Optional[str] = None,
        sasl_pass: Optional[str] = None,
        on_event: Optional[Callable[[IrcEvent], Coroutine[Any, Any, None]]] = None,
    ):
        self.server = server
        self.port = port
        self.tls = tls
        self.nick = nick
        self.user = user
        self.realname = realname
        self.channels = channels or []
        self.sasl_user = sasl_user
        self.sasl_pass = sasl_pass
        self.on_event = on_event

        self.reader: Optional[asyncio.StreamReader] = None
        self.writer: Optional[asyncio.StreamWriter] = None
        self._connected = False
        self._registered = False
        self._running = False
        self._sasl_in_progress = False

    @property
    def is_connected(self) -> bool:
        return self._connected and self.writer is not None

    @property
    def is_registered(self) -> bool:
        return self._registered

    async def connect(self):
        """Establish TCP/TLS connection with the IRC server."""
        ssl_ctx = None
        if self.tls:
            ssl_ctx = ssl.create_default_context()
            # Do not check hostname if server is IP address or local mock, but enable SNI
            ssl_ctx.check_hostname = False
            ssl_ctx.verify_mode = ssl.CERT_NONE

        logger.info(
            "Connecting to %s:%d (TLS=%s)...", self.server, self.port, self.tls
        )
        self.reader, self.writer = await asyncio.open_connection(
            host=self.server,
            port=self.port,
            ssl=ssl_ctx,
            server_hostname=self.server if self.tls else None,
        )
        self._connected = True
        self._registered = False
        logger.info("TCP socket established with %s:%d", self.server, self.port)

        # Clean username (IRC servers reject brackets '[' ']' in USER ident)
        clean_user = re.sub(r"[^a-zA-Z0-9_\-\.]", "_", self.user) or "bouncer"

        # Initiate IRC registration & capability negotiation
        if self.sasl_user and self.sasl_pass:
            self._sasl_in_progress = True
            await self.send_raw("CAP LS 302")
            await self.send_raw("CAP REQ :sasl")
        else:
            await self.send_raw("CAP LS 302")
            await self.send_raw("CAP END")

        await self.send_raw(f"NICK {self.nick}")
        await self.send_raw(f"USER {clean_user} 0 * :{self.realname}")

    async def send_raw(self, line: str):
        """Send a raw protocol line terminated with CRLF."""
        if not self.writer or self.writer.is_closing():
            raise ConnectionError("IRC socket is not connected")
        # Ensure no embedded CR/LF in line
        clean = line.replace("\r", "").replace("\n", "")
        # Log outgoing command, masking secret passwords
        if clean.startswith("AUTHENTICATE ") and clean != "AUTHENTICATE PLAIN":
            logger.info("IRC >> AUTHENTICATE [MASKED]")
        elif "NickServ :IDENTIFY" in clean:
            logger.info("IRC >> PRIVMSG NickServ :IDENTIFY [MASKED]")
        else:
            logger.info("IRC >> %s", clean)

        self.writer.write(f"{clean}\r\n".encode("utf-8"))
        await self.writer.drain()

    async def join_channels(self):
        """Join all configured channels."""
        for ch in self.channels:
            ch_clean = ch.strip()
            if ch_clean:
                logger.info("Joining channel: %s", ch_clean)
                await self.send_raw(f"JOIN {ch_clean}")

    async def run_read_loop(self):
        """Main line reader loop."""
        self._running = True
        while self._running:
            if not self.reader:
                break
            try:
                line_bytes = await self.reader.readline()
                if not line_bytes:
                    logger.warning("IRC connection closed by remote host (EOF)")
                    break

                try:
                    line = line_bytes.decode("utf-8")
                except UnicodeDecodeError:
                    line = line_bytes.decode("latin-1", errors="replace")

                line = line.rstrip("\r\n")
                if line:
                    logger.info("IRC << %s", line)
                    await self._handle_line(line)

            except asyncio.CancelledError:
                break
            except Exception as exc:
                logger.error("IRC read error: %s", exc)
                break

        await self.disconnect()

    async def _handle_line(self, line: str):
        # 1. Automatic PING / PONG
        if line.startswith("PING"):
            token = line.split(" ", 1)[1] if " " in line else ""
            await self.send_raw(f"PONG {token}")
            return

        # 2. Server ERROR line
        if line.startswith("ERROR") or " ERROR :" in line:
            logger.error("IRC Server Notice: %s", line)

        # 3. Capability Negotiation & SASL handling
        if " CAP " in line:
            parts = line.split()
            # Check for ACK of SASL (e.g. ":server CAP nick ACK :sasl" or ":server CAP * ACK sasl")
            if "ACK" in parts and any("sasl" in p.lower() for p in parts):
                logger.info("SASL capability acknowledged by server, sending AUTHENTICATE PLAIN...")
                await self.send_raw("AUTHENTICATE PLAIN")
                return
            elif "NAK" in parts and any("sasl" in p.lower() for p in parts):
                logger.warning("SASL capability NAKed by server (not supported or disabled). Ending CAP negotiation.")
                self._sasl_in_progress = False
                await self.send_raw("CAP END")
                return

        if self._sasl_in_progress:
            # Handle server AUTHENTICATE challenge (+ or :+)
            if line.startswith("AUTHENTICATE +") or line.startswith("AUTHENTICATE :+") or " AUTHENTICATE :+" in line or " AUTHENTICATE +" in line:
                logger.info("Server requested SASL credentials, sending base64 PLAIN auth...")
                auth_str = f"{self.sasl_user}\0{self.sasl_user}\0{self.sasl_pass}"
                b64 = base64.b64encode(auth_str.encode("utf-8")).decode("ascii")
                await self.send_raw(f"AUTHENTICATE {b64}")
                return
            elif " 903 " in line:  # RPL_SASLSUCCESS
                logger.info("SASL authentication successful (903 received)")
                self._sasl_in_progress = False
                await self.send_raw("CAP END")
            elif " 904 " in line or " 905 " in line or " 906 " in line:  # ERR_SASLFAIL
                logger.error("SASL authentication rejected by server: %s. Continuing registration...", line)
                self._sasl_in_progress = False
                await self.send_raw("CAP END")
            elif line.startswith("AUTHENTICATE *") or " AUTHENTICATE *" in line:
                logger.warning("SASL authentication aborted by server: %s", line)
                self._sasl_in_progress = False
                await self.send_raw("CAP END")

        # 4. RPL_WELCOME (001) -> Registered
        if " 001 " in line:
            self._registered = True
            logger.info("IRC registration complete (001 RPL_WELCOME received)")

            # NickServ identification fallback if password is set
            if self.sasl_pass:
                logger.info("Sending NickServ identification fallback...")
                await self.send_raw(f"PRIVMSG NickServ :IDENTIFY {self.sasl_pass}")

            # Join configured channels
            await self.join_channels()

        # 4. Nick collision handling (433 ERR_NICKNAMEINUSE)
        if " 433 " in line and not self._registered:
            alt_nick = f"{self.nick}_{random.randint(10, 99)}"
            logger.warning("Nick '%s' in use, trying '%s'", self.nick, alt_nick)
            self.nick = alt_nick
            await self.send_raw(f"NICK {self.nick}")

        # 5. Parse into structured event and dispatch
        event = parse_irc_line(line)
        if event and self.on_event:
            try:
                await self.on_event(event)
            except Exception as ev_err:
                logger.error("Error in on_event handler: %s", ev_err)

    async def disconnect(self):
        """Cleanly close IRC connection."""
        self._connected = False
        self._registered = False
        self._running = False
        if self.writer:
            try:
                if not self.writer.is_closing():
                    self.writer.write(b"QUIT :Bouncer disconnecting\r\n")
                    await self.writer.drain()
                    self.writer.close()
                    await self.writer.wait_closed()
            except Exception as exc:
                logger.debug("Error during IRC socket close: %s", exc)
            finally:
                self.writer = None
                self.reader = None
        logger.info("IRC connection closed")
