import unittest

from bouncer.channel_state import (
    ChannelState,
    parse_mode_line,
    parse_names_entry,
)


def ev(type_, channel="#tcpdirect", nick="", target="", text="", extra=None):
    return {
        "type": type_,
        "channel": channel,
        "nick": nick,
        "target": target,
        "text": text,
        "extra": extra or {},
    }


class TestParseNamesEntry(unittest.TestCase):
    def test_plain(self):
        self.assertEqual(parse_names_entry("alice"), ("alice", set()))

    def test_stacked_prefixes(self):
        nick, modes = parse_names_entry("@+alice")
        self.assertEqual(nick, "alice")
        self.assertEqual(modes, {"o", "v"})

    def test_owner(self):
        nick, modes = parse_names_entry("~carol")
        self.assertEqual((nick, modes), ("carol", {"q"}))


class TestParseModeLine(unittest.TestCase):
    def test_multi_target(self):
        self.assertEqual(
            parse_mode_line("+oo-v alice bob carol"),
            [(True, "o", "alice"), (True, "o", "bob"), (False, "v", "carol")],
        )

    def test_channel_mode_does_not_eat_a_nick(self):
        # +m takes no parameter; the nick after it belongs to +o.
        self.assertEqual(
            parse_mode_line("+mo alice"),
            [(True, "m", None), (True, "o", "alice")],
        )

    def test_ban_consumes_its_mask(self):
        self.assertEqual(
            parse_mode_line("+b *!*@bad.host"),
            [(True, "b", "*!*@bad.host")],
        )


class TestChannelState(unittest.TestCase):
    def test_names_staging_commits_only_on_366(self):
        st = ChannelState()
        st.apply_event(ev("names", extra={"names": ["@alice", "+bob", "carol"]}))
        # staged, not live: no snapshot yet
        self.assertEqual(st.snapshot("#tcpdirect"), [])
        st.apply_event(ev("names", extra={"names": ["dave"]}))
        self.assertEqual(st.snapshot("#tcpdirect"), [])
        self.assertTrue(st.apply_event(ev("names_end")))
        self.assertEqual(
            st.snapshot("#tcpdirect"),
            [
                {"nick": "alice", "modes": "o", "prefix": "@"},
                {"nick": "bob", "modes": "v", "prefix": "+"},
                {"nick": "carol", "modes": "", "prefix": ""},
                {"nick": "dave", "modes": "", "prefix": ""},
            ],
        )

    def test_names_replace_stale_members(self):
        st = ChannelState()
        st.apply_event(ev("join", nick="alice"))
        st.apply_event(ev("join", nick="mallory"))
        st.apply_event(ev("names", extra={"names": ["alice"]}))
        st.apply_event(ev("names_end"))
        self.assertEqual(
            [u["nick"] for u in st.snapshot("#tcpdirect")], ["alice"]
        )

    def test_join_part_quit_nick(self):
        st = ChannelState()
        st.apply_event(ev("join", nick="Alice"))
        st.apply_event(ev("join", nick="bob"))
        self.assertEqual(
            [u["nick"] for u in st.snapshot("#tcpdirect")], ["Alice", "bob"]
        )
        # nicks are case-insensitive: a part from "ALICE" removes Alice
        self.assertTrue(st.apply_event(ev("part", nick="ALICE")))
        self.assertEqual(
            [u["nick"] for u in st.snapshot("#tcpdirect")], ["bob"]
        )
        st.apply_event(ev("join", nick="carol", channel="#other"))
        self.assertTrue(st.apply_event(ev("quit", nick="bob")))
        self.assertEqual(st.snapshot("#tcpdirect"), [])
        # quit only removes the quitter; carol in #other is untouched
        self.assertEqual(
            [u["nick"] for u in st.snapshot("#other")], ["carol"]
        )
        st.apply_event(ev("join", nick="dave"))
        self.assertTrue(st.apply_event(ev("nick", nick="dave", target="david")))
        self.assertEqual(
            [u["nick"] for u in st.snapshot("#tcpdirect")], ["david"]
        )

    def test_mode_changes(self):
        st = ChannelState()
        st.apply_event(ev("join", nick="alice"))
        st.apply_event(ev("join", nick="bob"))
        st.apply_event(ev("join", nick="carol"))
        self.assertTrue(st.apply_event(ev("mode", nick="op", text="+oo-v alice bob carol")))
        snap = {u["nick"]: u for u in st.snapshot("#tcpdirect")}
        self.assertEqual(snap["alice"]["modes"], "o")
        self.assertEqual(snap["alice"]["prefix"], "@")
        self.assertEqual(snap["bob"]["modes"], "o")
        self.assertEqual(snap["carol"]["modes"], "")
        # op first in the snapshot, then voiced/plain alpha
        self.assertEqual(
            [u["nick"] for u in st.snapshot("#tcpdirect")],
            ["alice", "bob", "carol"],
        )
        self.assertTrue(st.apply_event(ev("mode", nick="op", text="-o alice")))
        self.assertEqual(st.snapshot("#tcpdirect")[0]["nick"], "bob")
        # de-voicing someone with no voice is not a change
        self.assertFalse(st.apply_event(ev("mode", nick="op", text="-v carol")))

    def test_mode_for_unknown_nick_records_them(self):
        st = ChannelState()
        self.assertTrue(st.apply_event(ev("mode", nick="op", text="+v ghost")))
        self.assertEqual(
            st.snapshot("#tcpdirect"),
            [{"nick": "ghost", "modes": "v", "prefix": "+"}],
        )

    def test_kick(self):
        st = ChannelState()
        st.apply_event(ev("join", nick="alice"))
        st.apply_event(ev("join", nick="bob"))
        self.assertTrue(
            st.apply_event(ev("kick", nick="alice", target="bob", extra={"victim": "bob"}))
        )
        self.assertEqual(
            [u["nick"] for u in st.snapshot("#tcpdirect")], ["alice"]
        )

    def test_prefix_for(self):
        st = ChannelState()
        self.assertEqual(st.prefix_for("#c", "alice"), "")
        st.add("#c", "alice", {"o"})
        self.assertEqual(st.prefix_for("#c", "alice"), "@")
        self.assertEqual(st.prefix_for("#c", "ALICE"), "@")
        st.add("#c", "bob", {"v"})
        self.assertEqual(st.prefix_for("#c", "bob"), "+")
        st.add("#c", "carol", {"o", "v"})
        self.assertEqual(st.prefix_for("#c", "carol"), "@")
        self.assertEqual(st.prefix_for("#other", "alice"), "")
        self.assertEqual(st.prefix_for("#c", "nobody"), "")

    def test_kick_self_clears_channel(self):
        st = ChannelState(self_nick="oz[bouncer]")
        st.apply_event(ev("join", nick="alice"))
        st.apply_event(ev("join", nick="oz[bouncer]"))
        self.assertTrue(
            st.apply_event(
                ev("kick", nick="alice", target="oz[bouncer]", extra={"victim": "oz[bouncer]"})
            )
        )
        # cleared, not merely emptied: the snapshot reports it as []
        # so the api overwrites the old stored list.
        self.assertEqual(st.snapshot_all(), {"#tcpdirect": []})

    def test_clear_all_tombstones_channels(self):
        st = ChannelState()
        st.apply_event(ev("join", nick="alice"))
        self.assertTrue(st.clear_all())
        self.assertEqual(st.snapshot_all(), {"#tcpdirect": []})
        # a second clear with nothing live is not a change
        self.assertFalse(st.clear_all())
        # rejoining rebuilds the list and drops the tombstone
        st.apply_event(ev("join", nick="bob"))
        self.assertEqual(
            st.snapshot("#tcpdirect"),
            [{"nick": "bob", "modes": "", "prefix": ""}],
        )


if __name__ == "__main__":
    unittest.main()
