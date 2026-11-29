import asyncio
import time
import unittest

from bouncer.send_queue import (
    OutboundMessage,
    SendQueue,
    format_irc_command,
    sanitize_and_split,
)


class TestSendQueue(unittest.IsolatedAsyncioTestCase):
    def test_sanitize_and_split(self):
        text = "Hello\r\nWorld\rAgain\nTest\0Injection\r\n"
        lines = sanitize_and_split(text)
        self.assertEqual(lines, ["Hello", "World", "Again", "TestInjection"])

    def test_format_irc_command(self):
        # privmsg
        cmds = format_irc_command("privmsg", "#general", "Line 1\nLine 2")
        self.assertEqual(
            cmds,
            ["PRIVMSG #general :Line 1", "PRIVMSG #general :Line 2"],
        )

        # action
        cmds = format_irc_command("action", "#general", "waves\nsmiles")
        self.assertEqual(
            cmds,
            [
                "PRIVMSG #general :\x01ACTION waves\x01",
                "PRIVMSG #general :\x01ACTION smiles\x01",
            ],
        )

        # join
        cmds = format_irc_command("join", "#chan1,#chan2", "")
        self.assertEqual(cmds, ["JOIN #chan1", "JOIN #chan2"])

        # part
        cmds = format_irc_command("part", "#chan1", "Leaving now")
        self.assertEqual(cmds, ["PART #chan1 :Leaving now"])

        # raw
        cmds = format_irc_command("raw", "", "PONG 12345\r\nMODE #chan +o user")
        self.assertEqual(cmds, ["PONG 12345", "MODE #chan +o user"])

    async def test_flood_pacing_and_ack(self):
        sent_lines = []
        send_timestamps = []
        acked_ids = []
        echoed = []

        async def mock_send(line: str):
            sent_lines.append(line)
            send_timestamps.append(time.monotonic())

        async def mock_ack(ids: list[str]):
            acked_ids.extend(ids)

        async def mock_echo(msg: OutboundMessage, line: str):
            echoed.append((msg.id, line))

        # Use a short delay of 100ms for testing
        queue = SendQueue(
            send_fn=mock_send,
            delay_ms=100,
            on_ack=mock_ack,
            on_echo=mock_echo,
        )
        queue.start()

        msg1 = OutboundMessage(
            id="msg-1",
            channel="#general",
            text="Hello world",
            kind="privmsg",
        )
        msg2 = OutboundMessage(
            id="msg-2",
            channel="#general",
            text="Multi\nLine",
            kind="privmsg",
        )

        queue.enqueue(msg1)
        queue.enqueue(msg2)

        # Wait for messages to process (3 lines total = ~200-300ms)
        await asyncio.sleep(0.4)
        await queue.stop()

        self.assertEqual(len(sent_lines), 3)
        self.assertEqual(sent_lines[0], "PRIVMSG #general :Hello world")
        self.assertEqual(sent_lines[1], "PRIVMSG #general :Multi")
        self.assertEqual(sent_lines[2], "PRIVMSG #general :Line")

        # Verify flood pacing: interval between sent lines >= 0.08s
        delta1 = send_timestamps[1] - send_timestamps[0]
        delta2 = send_timestamps[2] - send_timestamps[1]
        self.assertGreaterEqual(delta1, 0.08)
        self.assertGreaterEqual(delta2, 0.08)

        # Verify acks
        self.assertIn("msg-1", acked_ids)
        self.assertIn("msg-2", acked_ids)

        # Verify echoes
        self.assertEqual(len(echoed), 3)
        self.assertEqual(echoed[0][0], "msg-1")
        self.assertEqual(echoed[1][0], "msg-2")
        self.assertEqual(echoed[2][0], "msg-2")


if __name__ == "__main__":
    unittest.main()
