import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import mqtt_forwarder as fwd


class ForwarderTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        fwd.DATA_DIR = Path(self.tmp.name)
        fwd.INGEST_URL = "https://example.test/ingest"
        fwd.INGEST_TOKEN = "token"
        self.conn = fwd.connect_db()

    def tearDown(self):
        self.conn.close()
        self.tmp.cleanup()

    def test_persist_and_flush(self):
        now_ms = int(time.time() * 1000)
        fwd.persist(self.conn, "dataq/tracker/E8", {"class": "Car", "serial": "E8"}, now_ms)
        with patch.object(fwd, "post_batch") as post:
            sent = fwd.flush_once(self.conn)
        self.assertEqual(sent, 1)
        post.assert_called_once()
        payload = post.call_args[0][0][0]
        self.assertEqual(payload["topic"], "dataq/tracker/E8")
        self.assertEqual(payload["payload"]["class"], "Car")
        remaining = list(self.conn.execute("SELECT sent FROM outbox"))
        self.assertEqual(remaining[0][0], 1)
        archive = next((fwd.DATA_DIR / "archive").glob("*.jsonl"))
        line = json.loads(archive.read_text().splitlines()[0])
        self.assertEqual(line["topic"], "dataq/tracker/E8")

    def test_flush_keeps_rows_when_post_fails(self):
        fwd.persist(self.conn, "dataq/path", {"id": "1"}, int(time.time() * 1000))
        with patch.object(fwd, "post_batch", side_effect=RuntimeError("down")):
            with self.assertRaises(RuntimeError):
                fwd.flush_once(self.conn)
        sent = list(self.conn.execute("SELECT sent FROM outbox"))[0][0]
        self.assertEqual(sent, 0)

    def test_decode_json_and_text(self):
        self.assertEqual(fwd.decode_payload(b'{"x":1}'), {"x": 1})
        self.assertEqual(fwd.decode_payload(b"not-json"), "not-json")


if __name__ == "__main__":
    unittest.main()
