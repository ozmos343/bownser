import unittest

from bouncer.irc import parse_irc_line


class TestIrcParser(unittest.TestCase):
    def test_parse_privmsg(self):
        line = ":Alice!alice@gateway/vpn PRIVMSG #channel :Hello everyone!"
        event = parse_irc_line(line)
        self.assertIsNotNone(event)
        self.assertEqual(event.type, "privmsg")
        self.assertEqual(event.nick, "Alice")
        self.assertEqual(event.channel, "#channel")
        self.assertEqual(event.target, "#channel")
        self.assertEqual(event.text, "Hello everyone!")

    def test_parse_ctcp_action(self):
        line = ":Bob!bob@host PRIVMSG #channel :\x01ACTION jumps around\x01"
        event = parse_irc_line(line)
        self.assertIsNotNone(event)
        self.assertEqual(event.type, "action")
        self.assertEqual(event.nick, "Bob")
        self.assertEqual(event.channel, "#channel")
        self.assertEqual(event.text, "jumps around")

    def test_parse_notice(self):
        line = ":NickServ!services@services.irc.net NOTICE Bob :This nickname is registered."
        event = parse_irc_line(line)
        self.assertIsNotNone(event)
        self.assertEqual(event.type, "notice")
        self.assertEqual(event.nick, "NickServ")
        self.assertEqual(event.target, "Bob")
        self.assertEqual(event.text, "This nickname is registered.")

    def test_parse_join_part_quit(self):
        # JOIN
        j_event = parse_irc_line(":Charlie!charlie@host JOIN :#room")
        self.assertIsNotNone(j_event)
        self.assertEqual(j_event.type, "join")
        self.assertEqual(j_event.channel, "#room")
        self.assertEqual(j_event.nick, "Charlie")

        # PART
        p_event = parse_irc_line(":Charlie!charlie@host PART #room :Gotta go")
        self.assertIsNotNone(p_event)
        self.assertEqual(p_event.type, "part")
        self.assertEqual(p_event.channel, "#room")
        self.assertEqual(p_event.text, "Gotta go")

        # QUIT
        q_event = parse_irc_line(":Charlie!charlie@host QUIT :Ping timeout: 120 seconds")
        self.assertIsNotNone(q_event)
        self.assertEqual(q_event.type, "quit")
        self.assertEqual(q_event.nick, "Charlie")
        self.assertEqual(q_event.text, "Ping timeout: 120 seconds")

    def test_parse_nick_topic_mode(self):
        # NICK
        n_event = parse_irc_line(":OldNick!user@host NICK :NewNick")
        self.assertIsNotNone(n_event)
        self.assertEqual(n_event.type, "nick")
        self.assertEqual(n_event.nick, "OldNick")
        self.assertEqual(n_event.text, "NewNick")

        # TOPIC command
        t_event = parse_irc_line(":Admin!admin@host TOPIC #lobby :Welcome to the lounge!")
        self.assertIsNotNone(t_event)
        self.assertEqual(t_event.type, "topic")
        self.assertEqual(t_event.channel, "#lobby")
        self.assertEqual(t_event.text, "Welcome to the lounge!")

        # RPL_TOPIC (332)
        r_event = parse_irc_line(":irc.server.com 332 Bouncer #lobby :Server topic message")
        self.assertIsNotNone(r_event)
        self.assertEqual(r_event.type, "topic")
        self.assertEqual(r_event.channel, "#lobby")
        self.assertEqual(r_event.text, "Server topic message")

        # MODE
        m_event = parse_irc_line(":Admin!admin@host MODE #lobby +o User1")
        self.assertIsNotNone(m_event)
        self.assertEqual(m_event.type, "mode")
        self.assertEqual(m_event.channel, "#lobby")
        self.assertEqual(m_event.text, "+o User1")

    def test_parse_kick_and_names(self):
        k_event = parse_irc_line(":Admin!admin@host KICK #lobby Spammer :no spam here")
        self.assertIsNotNone(k_event)
        self.assertEqual(k_event.type, "kick")
        self.assertEqual(k_event.channel, "#lobby")
        self.assertEqual(k_event.nick, "Admin")
        self.assertEqual(k_event.target, "Spammer")
        self.assertEqual(k_event.text, "no spam here")
        self.assertEqual(k_event.extra.get("victim"), "Spammer")

        # RPL_NAMREPLY (353): stacked prefixes survive in extra
        n_event = parse_irc_line(":irc.server.com 353 Bouncer = #lobby :@Alice +Bob Carol")
        self.assertIsNotNone(n_event)
        self.assertEqual(n_event.type, "names")
        self.assertEqual(n_event.channel, "#lobby")
        self.assertEqual(n_event.extra.get("names"), ["@Alice", "+Bob", "Carol"])

        # RPL_ENDOFNAMES (366)
        e_event = parse_irc_line(":irc.server.com 366 Bouncer #lobby :End of /NAMES list")
        self.assertIsNotNone(e_event)
        self.assertEqual(e_event.type, "names_end")
        self.assertEqual(e_event.channel, "#lobby")


if __name__ == "__main__":
    unittest.main()
