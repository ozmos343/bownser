import asyncio
import time
import unittest

from bouncer.burst import BurstManager


class TestBurstManager(unittest.IsolatedAsyncioTestCase):
    async def test_normal_chat_burst(self):
        emitted = []

        async def mock_emit(events):
            emitted.extend(events)

        # 50ms burst window for fast test execution
        manager = BurstManager(emit_fn=mock_emit, window_sec=0.05, enabled=True)

        ev1 = {"id": "1", "type": "privmsg", "channel": "#chan", "nick": "alice", "text": "hello"}
        ev2 = {"id": "2", "type": "privmsg", "channel": "#chan", "nick": "alice", "text": "how are you?"}

        await manager.ingest_event(ev1)
        await manager.ingest_event(ev2)

        # Not yet emitted before window expires
        self.assertEqual(len(emitted), 0)

        # Wait for burst window to seal
        await asyncio.sleep(0.1)

        # Both normal messages emitted
        self.assertEqual(len(emitted), 2)
        self.assertEqual(emitted[0]["id"], "1")
        self.assertEqual(emitted[1]["id"], "2")

    async def test_art_burst_collapses_to_summary(self):
        emitted = []

        async def mock_emit(events):
            emitted.extend(events)

        manager = BurstManager(emit_fn=mock_emit, window_sec=0.05, enabled=True)

        art_lines = [
            "  /\\_/\\  ",
            " ( o.o ) ",
            "  > ^ <  ",
        ]
        for i, line in enumerate(art_lines):
            ev = {
                "id": f"art-{i}",
                "type": "privmsg",
                "channel": "#chan",
                "nick": "art_bot",
                "text": line,
                "ts": 1000.0 + i,
            }
            await manager.ingest_event(ev)

        # Wait for burst window to seal
        await asyncio.sleep(0.1)

        # Should be reduced to exactly 1 summary event!
        self.assertEqual(len(emitted), 1)
        summary = emitted[0]
        self.assertTrue(summary.get("is_art"))
        self.assertEqual(summary.get("burst_count"), 3)
        self.assertEqual(summary.get("nick"), "art_bot")
        self.assertEqual(summary.get("channel"), "#chan")
        self.assertIn("ansi art block: 3 lines from art_bot", summary.get("text", ""))

    async def test_non_chat_events_pass_through_immediately(self):
        emitted = []

        async def mock_emit(events):
            emitted.extend(events)

        manager = BurstManager(emit_fn=mock_emit, window_sec=0.5, enabled=True)

        join_ev = {"id": "j1", "type": "join", "channel": "#chan", "nick": "bob", "text": ""}
        await manager.ingest_event(join_ev)

        # Emitted immediately without waiting for any burst window
        self.assertEqual(len(emitted), 1)
        self.assertEqual(emitted[0]["id"], "j1")

    async def test_flush_all_on_shutdown(self):
        emitted = []

        async def mock_emit(events):
            emitted.extend(events)

        manager = BurstManager(emit_fn=mock_emit, window_sec=5.0, enabled=True)

        ev = {"id": "1", "type": "privmsg", "channel": "#chan", "nick": "charlie", "text": "hey"}
        await manager.ingest_event(ev)

        self.assertEqual(len(emitted), 0)

        # Force immediate flush (e.g. during daemon shutdown)
        await manager.flush_all()

        self.assertEqual(len(emitted), 1)
        self.assertEqual(emitted[0]["id"], "1")


if __name__ == "__main__":
    unittest.main()
