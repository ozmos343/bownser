import json
import shutil
import tempfile
from pathlib import Path
import unittest

from bouncer.archiver import DriveArchiver, NdjsonLogger


class TestArchiver(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.test_dir = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.test_dir, ignore_errors=True)

    async def test_ndjson_logger(self):
        logger = NdjsonLogger(log_dir=self.test_dir)
        ev1 = {"id": "1", "ts": 1732800000.0, "type": "privmsg", "text": "hello"}
        ev2 = {"id": "2", "ts": 1732800001.0, "type": "join", "text": ""}

        await logger.log_event(ev1)
        await logger.log_events([ev2])

        files = list(Path(self.test_dir).glob("irc-*.ndjson"))
        self.assertEqual(len(files), 1)

        with open(files[0], "r", encoding="utf-8") as f:
            lines = [json.loads(line) for line in f if line.strip()]

        self.assertEqual(len(lines), 2)
        self.assertEqual(lines[0]["id"], "1")
        self.assertEqual(lines[1]["id"], "2")

    async def test_drive_archiver_isolated(self):
        archiver = DriveArchiver(
            log_dir=self.test_dir,
            flush_interval_sec=1,
            drive_folder_id="test-folder",
            service_account_key=None,
        )
        archiver.start()
        await archiver.stop()
        self.assertFalse(archiver._running)


if __name__ == "__main__":
    unittest.main()
