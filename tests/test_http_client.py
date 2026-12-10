import io
import json
import unittest
from unittest.mock import MagicMock, patch
import urllib.error

from bouncer.http_client import BouncerApiClient


class TestHttpClient(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.client = BouncerApiClient(
            api_base="https://test.api.click/api/bouncer",
            api_token="test-secret-token",
        )

    @patch("urllib.request.urlopen")
    async def test_ingest_success(self, mock_urlopen):
        mock_resp = MagicMock()
        mock_resp.status = 200
        mock_resp.read.return_value = b'{"success":true,"count":2}'
        mock_urlopen.return_value.__enter__.return_value = mock_resp

        events = [
            {"id": "ev1", "type": "privmsg", "channel": "#chan", "text": "hi"},
            {"id": "ev2", "type": "join", "channel": "#chan", "text": ""},
        ]
        result = await self.client.ingest(events)
        self.assertTrue(result)

        # Inspect request
        req = mock_urlopen.call_args[0][0]
        self.assertEqual(req.full_url, "https://test.api.click/api/bouncer/ingest")
        self.assertEqual(req.get_method(), "POST")
        self.assertEqual(req.headers.get("Authorization"), "Bearer test-secret-token")
        sent_body = json.loads(req.data.decode("utf-8"))
        self.assertEqual(sent_body, {"events": events})

    @patch("urllib.request.urlopen")
    async def test_ingest_failure(self, mock_urlopen):
        mock_urlopen.side_effect = urllib.error.URLError("Connection refused")
        events = [{"id": "ev1", "type": "privmsg", "channel": "#chan", "text": "hi"}]
        result = await self.client.ingest(events)
        self.assertFalse(result)

    @patch("urllib.request.urlopen")
    async def test_ingest_with_status(self, mock_urlopen):
        mock_resp = MagicMock()
        mock_resp.status = 200
        mock_resp.read.return_value = b'{"ok":true}'
        mock_urlopen.return_value.__enter__.return_value = mock_resp

        events = [{"id": "ev1", "type": "privmsg", "channel": "#chan", "text": "hi"}]
        result = await self.client.ingest(
            events, status={"nick": "oz", "server": "ircd.chat"})
        self.assertTrue(result)

        req = mock_urlopen.call_args[0][0]
        sent_body = json.loads(req.data.decode("utf-8"))
        self.assertEqual(sent_body, {
            "events": events,
            "status": {"nick": "oz", "server": "ircd.chat"},
        })

    @patch("urllib.request.urlopen")
    async def test_ingest_status_only_still_posts(self, mock_urlopen):
        # the heartbeat: no events, no users, just status. it must be a
        # real post, not swallowed by the empty-payload early return —
        # otherwise a quiet channel never refreshes the ui pill.
        mock_resp = MagicMock()
        mock_resp.status = 200
        mock_resp.read.return_value = b'{"ok":true}'
        mock_urlopen.return_value.__enter__.return_value = mock_resp

        result = await self.client.ingest(
            [], status={"nick": "oz", "server": "ircd.chat"})
        self.assertTrue(result)
        self.assertTrue(mock_urlopen.called)
        req = mock_urlopen.call_args[0][0]
        sent_body = json.loads(req.data.decode("utf-8"))
        self.assertEqual(sent_body, {
            "events": [],
            "status": {"nick": "oz", "server": "ircd.chat"},
        })

    @patch("urllib.request.urlopen")
    async def test_ingest_empty_no_status_is_noop(self, mock_urlopen):
        result = await self.client.ingest([])
        self.assertTrue(result)
        self.assertFalse(mock_urlopen.called)

    @patch("urllib.request.urlopen")
    async def test_get_outbox_array_and_envelope(self, mock_urlopen):
        # 1. Direct array response
        mock_resp = MagicMock()
        mock_resp.status = 200
        mock_resp.read.return_value = b'[{"id":"m1","channel":"#c","text":"hello","kind":"privmsg"}]'
        mock_urlopen.return_value.__enter__.return_value = mock_resp

        items = await self.client.get_outbox()
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["id"], "m1")

        # 2. Envelope response {"messages": [...]}
        mock_resp.read.return_value = b'{"messages":[{"id":"m2","channel":"#c","text":"yo"}]}'
        items = await self.client.get_outbox()
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["id"], "m2")

    @patch("urllib.request.urlopen")
    async def test_ack_success(self, mock_urlopen):
        mock_resp = MagicMock()
        mock_resp.status = 200
        mock_resp.read.return_value = b'{"success":true,"acked":2}'
        mock_urlopen.return_value.__enter__.return_value = mock_resp

        result = await self.client.ack(["m1", "m2"])
        self.assertTrue(result)

        req = mock_urlopen.call_args[0][0]
        self.assertEqual(req.full_url, "https://test.api.click/api/bouncer/ack")
        self.assertEqual(req.get_method(), "POST")
        sent_body = json.loads(req.data.decode("utf-8"))
        self.assertEqual(sent_body, {"ids": ["m1", "m2"]})


if __name__ == "__main__":
    unittest.main()
