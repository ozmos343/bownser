"""
Per-channel membership state: who is in each channel and with what modes.

This is the daemon's single source of truth for the user list. It is fed
every membership-changing IRC event (join, part, quit, nick, kick, mode,
353/366 NAMES) and nothing else mutates it, so the snapshot it produces
is always the state as it stands right now — no incremental patching on
the UI side can drift away from it, because the UI replaces its whole
list from each snapshot.

Modes tracked (IRC channel user modes):
    q owner  ~    a admin  &    o op  @    h halfop  %    v voice  +
Stored as mode letters; the prefix is derived from the highest mode a
nick holds. Nicks are keyed case-insensitively (IRC nicks are), with
the display casing taken from the most recent event that named them.
"""

from typing import Any, Dict, List, Optional

# mode letter -> prefix char, highest privilege first.
MODE_PREFIX = {"q": "~", "a": "&", "o": "@", "h": "%", "v": "+"}
MODE_RANK = {"q": 0, "a": 1, "o": 2, "h": 3, "v": 4}
# mode letters that take a nick target in a MODE line.
USER_MODES = set(MODE_PREFIX.keys())
# mode letters that take a parameter in a MODE line (user modes plus the
# channel modes that carry one). Only USER_MODES mutate membership, but
# the rest still consume a parameter, or the targets shift by one.
PARAM_MODES_ADD = USER_MODES | {"b", "e", "I", "k", "l"}
PARAM_MODES_DEL = USER_MODES | {"b", "e", "I"}


def _key(nick: str) -> str:
    return nick.lower()


def _modes_str(modes) -> str:
    """Canonical mode string, highest privilege first, e.g. 'ov'."""
    return "".join(sorted(modes, key=lambda m: MODE_RANK.get(m, 99)))


def _prefix(modes) -> str:
    for letter in ("q", "a", "o", "h", "v"):
        if letter in modes:
            return MODE_PREFIX[letter]
    return ""


def parse_names_entry(entry: str):
    """
    Parse one NAMES entry such as '@+nick' or '~nick' into
    (nick, set-of-mode-letters). Prefixes stack: '@+nick' is op+voice.
    """
    modes = set()
    i = 0
    prefix_to_mode = {v: k for k, v in MODE_PREFIX.items()}
    while i < len(entry) and entry[i] in prefix_to_mode:
        modes.add(prefix_to_mode[entry[i]])
        i += 1
    return entry[i:], modes


def parse_mode_line(mode_str: str):
    """
    Parse a MODE argument string such as '+oo-v nick1 nick2 nick3' into
    a list of (adding: bool, mode_letter: str, target: str|None).
    Only parameter-taking modes consume a target; the rest do not.
    """
    parts = mode_str.split()
    if not parts:
        return []
    changes = parts[0]
    targets = parts[1:]
    out = []
    adding = True
    ti = 0
    for ch in changes:
        if ch == "+":
            adding = True
        elif ch == "-":
            adding = False
        else:
            param_modes = PARAM_MODES_ADD if adding else PARAM_MODES_DEL
            target = None
            if ch in param_modes and ti < len(targets):
                target = targets[ti]
                ti += 1
            out.append((adding, ch, target))
    return out


class ChannelState:
    """Membership + modes for every channel the daemon is in."""

    def __init__(self, self_nick: str = ""):
        # channel (as given, e.g. '#tcpdirect') -> {nick_key: {'nick': display, 'modes': set}}
        self._channels: Dict[str, Dict[str, Dict[str, Any]]] = {}
        # staging for a NAMES reply in progress: channel -> same shape.
        # 353 arrives in possibly several messages; 366 commits the stage.
        self._names_stage: Dict[str, Dict[str, Dict[str, Any]]] = {}
        # the daemon's own nick: a kick naming it clears the channel.
        self.self_nick = self_nick
        # channels whose membership was cleared (reconnect, kick) and
        # not yet rebuilt by a NAMES reply. snapshot_all reports them
        # as empty, so the api overwrites the old stored list instead
        # of leaving a stale one up for the ui to show as current.
        self._cleared = set()

    # ------------------------------------------------------------ read ---
    def channels(self) -> List[str]:
        return sorted(self._channels.keys())

    def prefix_for(self, channel: str, nick: str) -> str:
        """The role prefix a nick holds in a channel right now, or ''.
        The daemon stamps this onto each message as it arrives, so the
        stored row shows the role its author had when it was written —
        the way a normal irc client shows @nick — even if the nick is
        deopped later. A nick with no record has no prefix."""
        users = self._channels.get(channel or "")
        if not users or not nick:
            return ""
        entry = users.get(_key(nick))
        if not entry:
            return ""
        return _prefix(entry["modes"])

    def snapshot(self, channel: str) -> List[Dict[str, str]]:
        """One channel's users, ops first, then halfops, voiced, plain, alpha inside each tier."""
        users = self._channels.get(channel, {})
        rows = []
        for entry in users.values():
            modes = _modes_str(entry["modes"])
            rows.append({"nick": entry["nick"], "modes": modes, "prefix": _prefix(entry["modes"])})
        rows.sort(key=lambda r: (MODE_RANK.get(r["modes"][:1], 99) if r["modes"] else 5, r["nick"].lower()))
        return rows

    def snapshot_all(self) -> Dict[str, List[Dict[str, str]]]:
        out = {ch: self.snapshot(ch) for ch in self.channels()}
        for ch in sorted(self._cleared):
            out.setdefault(ch, [])
        return out

    # ---------------------------------------------------------- mutate ---
    def _ensure(self, channel: str) -> Dict[str, Dict[str, Any]]:
        self._cleared.discard(channel)
        return self._channels.setdefault(channel, {})

    def add(self, channel: str, nick: str, modes=None) -> bool:
        if not channel or not nick:
            return False
        users = self._ensure(channel)
        key = _key(nick)
        modes = set(modes or [])
        if key in users and users[key]["modes"] == modes and users[key]["nick"] == nick:
            return False
        users[key] = {"nick": nick, "modes": modes}
        return True

    def remove(self, channel: str, nick: str) -> bool:
        users = self._channels.get(channel)
        if not users:
            return False
        if _key(nick) in users:
            del users[_key(nick)]
            return True
        return False

    def remove_everywhere(self, nick: str) -> bool:
        changed = False
        for channel in list(self._channels.keys()):
            changed = self.remove(channel, nick) or changed
        return changed

    def rename(self, old_nick: str, new_nick: str) -> bool:
        if not old_nick or not new_nick:
            return False
        changed = False
        for users in self._channels.values():
            key = _key(old_nick)
            if key in users:
                entry = users.pop(key)
                entry["nick"] = new_nick
                users[_key(new_nick)] = entry
                changed = True
        return changed

    def apply_mode(self, channel: str, mode_str: str) -> bool:
        """Apply a MODE line to a channel's membership. Returns True if any nick's modes changed."""
        if not channel:
            return False
        changed = False
        for adding, letter, target in parse_mode_line(mode_str):
            if letter not in USER_MODES or not target:
                continue
            users = self._ensure(channel)
            key = _key(target)
            if key not in users:
                # mode for someone we have no record of (missed their
                # join, or a NAMES gap): record them, modes included,
                # rather than dropping the change.
                users[key] = {"nick": target, "modes": set()}
            modes = users[key]["modes"]
            if adding:
                if letter not in modes:
                    modes.add(letter)
                    changed = True
            else:
                if letter in modes:
                    modes.discard(letter)
                    changed = True
        return changed

    def names_begin(self, channel: str) -> None:
        """Start (or restart) staging a NAMES reply for a channel."""
        self._names_stage[channel] = {}

    def names_add(self, channel: str, entries: List[str]) -> None:
        stage = self._names_stage.setdefault(channel, {})
        for entry in entries:
            if not entry:
                continue
            nick, modes = parse_names_entry(entry)
            if nick:
                stage[_key(nick)] = {"nick": nick, "modes": modes}

    def names_end(self, channel: str) -> bool:
        """Commit a staged NAMES reply as the channel's whole membership."""
        stage = self._names_stage.pop(channel, None)
        if stage is None:
            return False
        self._cleared.discard(channel)
        old = self._channels.get(channel, {})
        if old == stage:
            return False
        self._channels[channel] = stage
        return True

    def clear(self, channel: str) -> bool:
        if channel in self._channels:
            del self._channels[channel]
            self._cleared.add(channel)
            return True
        return False

    def clear_all(self) -> bool:
        if not self._channels:
            return False
        self._cleared.update(self._channels.keys())
        self._channels.clear()
        self._names_stage.clear()
        return True

    # ---------------------------------------------------------- events ---
    def apply_event(self, event: Dict[str, Any]) -> bool:
        """
        Feed one parsed IRC event dict (the shape IrcEvent.to_dict()
        produces, plus 'extra' where the parser carries it) into the
        state. Returns True when the membership snapshot changed.
        """
        ev_type = (event.get("type") or "").lower()
        channel = event.get("channel") or ""
        nick = event.get("nick") or ""
        extra = event.get("extra") or {}

        if ev_type == "join":
            return self.add(channel, nick)
        if ev_type == "part":
            return self.remove(channel, nick)
        if ev_type == "quit":
            return self.remove_everywhere(nick)
        if ev_type == "nick":
            new_nick = event.get("target") or event.get("text") or ""
            return self.rename(nick, new_nick)
        if ev_type == "kick":
            victim = extra.get("victim") or event.get("target") or ""
            if victim and self.self_nick and _key(victim) == _key(self.self_nick):
                # the daemon itself was kicked: the channel is gone
                # from its point of view until it rejoins.
                return self.clear(channel)
            return self.remove(channel, victim) if victim else False
        if ev_type == "mode":
            return self.apply_mode(channel, event.get("text") or "")
        if ev_type == "names":
            names = extra.get("names") or []
            if extra.get("names_begin"):
                self.names_begin(channel)
            self.names_add(channel, names)
            return False  # not committed until names_end
        if ev_type == "names_end":
            return self.names_end(channel)
        return False
