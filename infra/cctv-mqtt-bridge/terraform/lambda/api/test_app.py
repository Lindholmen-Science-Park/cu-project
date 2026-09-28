import json
import os
import unittest
from unittest.mock import MagicMock, patch

os.environ["TABLE_NAME"] = "test-events"
os.environ["ARCHIVE_BUCKET"] = ""
os.environ["INGEST_TOKEN"] = "ingest-secret"
os.environ["READ_TOKEN"] = "read-secret"
os.environ["TTL_SECONDS"] = "120"


class IngestApiTests(unittest.TestCase):
    def setUp(self):
        import importlib
        import app as api

        importlib.reload(api)
        self.api = api

    def test_events_open_without_token(self):
        with patch.object(self.api, "query_events", return_value={"events": [], "count": 0}):
            resp = self.api.handler(
                {
                    "requestContext": {"http": {"method": "GET"}},
                    "rawPath": "/events",
                    "queryStringParameters": {"limit": "10"},
                },
                None,
            )
        self.assertEqual(resp["statusCode"], 200)
        self.assertEqual(json.loads(resp["body"])["count"], 0)

    def test_ingest_rejects_missing_token(self):
        resp = self.api.handler(
            {
                "requestContext": {"http": {"method": "POST"}},
                "rawPath": "/ingest",
                "body": json.dumps({"messages": [{"topic": "dataq/tracker", "payload": "{}"}]}),
            },
            None,
        )
        self.assertEqual(resp["statusCode"], 401)

    def test_to_item_extracts_serial(self):
        item = self.api._to_item(
            {
                "topic": "dataq/tracker/E827251337F8",
                "payload": {"class": "Car", "serial": "E827251337F8", "x": 43},
                "received_at_ms": 1769589437004,
                "id": "abc",
            },
            1769589437004,
            99,
        )
        self.assertEqual(item["serial"], "E827251337F8")
        self.assertEqual(item["pk"], "h#2026-01-28T08")
        self.assertIn("Car", item["payload"])

    @patch("app._put_items")
    def test_ingest_accepts_batch(self, put_items):
        resp = self.api.handler(
            {
                "requestContext": {"http": {"method": "POST"}},
                "rawPath": "/ingest",
                "headers": {"x-api-key": "ingest-secret"},
                "body": json.dumps(
                    {
                        "messages": [
                            {
                                "topic": "dataq/tracker/E827251337F8",
                                "payload": {"class": "Car", "serial": "E827251337F8"},
                                "received_at_ms": 1769589437004,
                            }
                        ]
                    }
                ),
            },
            None,
        )
        self.assertEqual(resp["statusCode"], 200)
        self.assertEqual(json.loads(resp["body"])["accepted"], 1)
        self.assertEqual(json.loads(resp["body"])["stored"], 1)
        put_items.assert_called_once()

    def test_tracker_sampled_once_per_window(self):
        self.api._tracker_sample_bucket.clear()
        now = 1_790_170_000_000
        a = {
            "topic": "dataq/tracker/CAM1",
            "payload": {"id": "obj1", "serial": "CAM1", "timestamp": now, "x": 1},
            "received_at_ms": now,
        }
        b = {
            "topic": "dataq/tracker/CAM1",
            "payload": {"id": "obj1", "serial": "CAM1", "timestamp": now + 5000, "x": 2},
            "received_at_ms": now + 5000,
        }
        path = {
            "topic": "dataq/path",
            "payload": {"id": "obj1", "serial": "CAM1"},
            "received_at_ms": now,
        }
        self.assertTrue(self.api._keep_message(a, now))
        self.assertFalse(self.api._keep_message(b, now + 5000))
        self.assertTrue(self.api._keep_message(path, now))

    def test_query_filters_serial(self):
        table = MagicMock()
        table.query.return_value = {
            "Items": [
                {
                    "id": "1",
                    "topic": "dataq/tracker",
                    "payload": '{"serial":"AAA"}',
                    "receivedAtMs": 1,
                    "serial": "AAA",
                },
                {
                    "id": "2",
                    "topic": "dataq/tracker",
                    "payload": '{"serial":"BBB"}',
                    "receivedAtMs": 2,
                    "serial": "BBB",
                },
            ]
        }
        with patch.object(self.api, "_table", return_value=table):
            result = self.api.query_events({"topic": "dataq/tracker", "serial": "BBB", "limit": "10"})
        self.assertEqual(result["count"], 1)
        self.assertEqual(result["events"][0]["serial"], "BBB")


if __name__ == "__main__":
    unittest.main()
