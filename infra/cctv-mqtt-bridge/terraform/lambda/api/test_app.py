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

    @patch("app._upsert_hourly")
    @patch("app._put_items")
    def test_ingest_accepts_batch(self, put_items, _upsert_hourly):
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
        self.assertNotIn("hourly", result)

    def test_raw_and_aggregate_share_hourly_summary(self):
        hour = 1_790_913_600_000
        raw_messages = [
            {
                "id": "raw-1",
                "topic": "dataq/tracker/CAM1",
                "payload": {
                    "class": "Human",
                    "serial": "CAM1",
                    "timestamp": hour + 10_000,
                    "confidence": 15,
                    "id": "obj-1",
                },
                "received_at_ms": hour + 3_700_000,
            },
            {
                "id": "raw-2",
                "topic": "dataq/tracker/CAM1",
                "payload": {
                    "class": "Human",
                    "serial": "CAM1",
                    "timestamp": hour + 120_000,
                    "confidence": 42,
                    "id": "obj-2",
                },
                "received_at_ms": hour + 3_800_000,
            },
        ]
        aggregate = {
            "id": "broker-msg",
            "topic": "aggregate/hourly/dataq/tracker/CAM1",
            "payload": {
                "schema_version": 1,
                "aggregate_kind": "hourly_detection_summary",
                "id": "agg-hourly:1790913600000:dataq/tracker/CAM1:Human",
                "bucket_start_ms": hour,
                "source_topic": "dataq/tracker/CAM1",
                "topic_family": "dataq/tracker",
                "serial": "CAM1",
                "class": "Human",
                "count": 2,
                "first_seen_ms": hour + 10_000,
                "last_seen_ms": hour + 120_000,
                "max_confidence": 42,
                "latest": raw_messages[1]["payload"],
            },
            "received_at_ms": hour + 3_900_000,
        }
        raw_state = None
        for message in raw_messages:
            raw_state = self.api.merge_hourly(raw_state, self.api.normalize_observation(message, hour))
        aggregate_state = self.api.merge_hourly(None, self.api.normalize_observation(aggregate, hour))
        self.assertEqual(_hourly_fields(raw_state), _hourly_fields(aggregate_state))
        self.assertEqual(raw_state["hourStartMs"], hour)
        self.assertNotEqual(raw_state["sources"], aggregate_state["sources"])

        replayed = dict(aggregate)
        replayed["payload"] = dict(aggregate["payload"], count=9, max_confidence=40, last_seen_ms=hour + 400_000, latest={"id": "obj-9"})
        combined = self.api.merge_hourly(raw_state, self.api.normalize_observation(aggregate, hour))
        combined = self.api.merge_hourly(combined, self.api.normalize_observation(replayed, hour))
        self.assertEqual(combined["count"], 2 + 9)
        self.assertEqual(combined["firstSeenMs"], hour + 10_000)
        self.assertEqual(combined["lastSeenMs"], hour + 400_000)
        self.assertEqual(combined["maxConfidence"], 42)
        self.assertEqual(combined["latest"], {"id": "obj-9"})

    @patch("app._put_items")
    def test_ingest_merges_replayed_aggregate_with_raw(self, put_items):
        hour = 1_790_913_600_000
        table = _MemoryTable()
        raw = {
            "id": "raw-1",
            "topic": "dataq/tracker/CAM1",
            "payload": {"class": "Human", "serial": "CAM1", "timestamp": hour + 120_000, "confidence": 15, "id": "obj-1"},
            "received_at_ms": hour + 3_700_000,
        }
        aggregate = {
            "id": "broker-1",
            "topic": "aggregate/hourly/dataq/tracker/CAM1",
            "payload": {
                "aggregate_kind": "hourly_detection_summary",
                "id": "agg-hourly:1790913600000:dataq/tracker/CAM1:Human",
                "bucket_start_ms": hour,
                "source_topic": "dataq/tracker/CAM1",
                "topic_family": "dataq/tracker",
                "serial": "CAM1",
                "class": "Human",
                "count": 5,
                "first_seen_ms": hour + 1_000,
                "last_seen_ms": hour + 50_000,
                "max_confidence": 42,
                "latest": {"id": "obj-5"},
            },
            "received_at_ms": hour + 10_000,
        }
        with patch.object(self.api, "_table", return_value=table):
            first = self.api.ingest({"messages": [raw, aggregate]})
            updated = dict(aggregate)
            updated["payload"] = dict(aggregate["payload"], count=7, last_seen_ms=hour + 200_000, latest={"id": "obj-7"})
            second = self.api.ingest({"messages": [updated]})
        self.assertEqual(first["stored"], 2)
        self.assertEqual(second["stored"], 1)
        self.assertEqual(len(table.items), 1)
        item = next(iter(table.items.values()))
        self.assertEqual(item["count"], 1 + 7)
        self.assertEqual(item["firstSeenMs"], hour + 1_000)
        self.assertEqual(item["lastSeenMs"], hour + 200_000)
        self.assertEqual(item["maxConfidence"], 42)
        self.assertEqual(json.loads(item["latest"]), {"id": "obj-7"})
        self.assertEqual(item["topicFamily"], "dataq/tracker")
        self.assertEqual(put_items.call_count, 1)
        stored_raw = put_items.call_args_list[0].args[0]
        self.assertEqual(len(stored_raw), 1)
        self.assertEqual(stored_raw[0]["topic"], "dataq/tracker/CAM1")

    def test_query_keeps_raw_events_when_tracker_is_present(self):
        hour = 1_790_913_600_000
        raw_item = {
            "id": "1",
            "topic": "dataq/tracker/CAM1",
            "payload": '{"class":"Human","serial":"CAM1","id":"obj-1"}',
            "receivedAtMs": hour + 1_000,
            "serial": "CAM1",
            "sk": f"{hour + 1000:020d}#1",
        }
        hourly_item = _hourly_item(hour, count=7)

        def query(**kwargs):
            if "begins_with" in kwargs.get("KeyConditionExpression", ""):
                return {"Items": [hourly_item]}
            return {"Items": [raw_item]}

        table = MagicMock()
        table.query.side_effect = query
        with patch.object(self.api, "_table", return_value=table):
            result = self.api.query_events({"since": str(hour), "until": str(hour + 60_000), "limit": "10"})
        self.assertEqual(result["count"], 1)
        self.assertEqual(result["events"][0]["id"], "1")
        self.assertEqual(result["events"][0]["payload"]["id"], "obj-1")
        self.assertNotIn("hourly", result)

    def test_query_projects_latest_hour_when_window_has_no_tracker(self):
        hour = 1_790_913_600_000
        older = _hourly_item(hour - 3_600_000, count=3, serial="OLD")
        latest = _hourly_item(hour, count=7, serial="CAM1")
        latest_bag = _hourly_item(hour, count=2, serial="CAM1", class_name="Bag")

        def query(**kwargs):
            if "begins_with" not in kwargs.get("KeyConditionExpression", ""):
                return {"Items": []}
            pk = kwargs["ExpressionAttributeValues"][":pk"]
            if pk == self.api._hour_pk(hour):
                return {"Items": [latest, latest_bag]}
            if pk == self.api._hour_pk(hour - 3_600_000):
                return {"Items": [older]}
            return {"Items": []}

        table = MagicMock()
        table.query.side_effect = query
        now = hour + 60_000
        with patch.object(self.api, "_table", return_value=table), patch.object(self.api.time, "time", return_value=now / 1000):
            result = self.api.query_events({"since": str(now - 90_000), "until": str(now), "limit": "10"})
        self.assertEqual(result["count"], 1)
        event = result["events"][0]
        self.assertEqual(event["topic"], "dataq/event/ScenarioANY")
        self.assertEqual(event["serial"], "CAM1")
        self.assertEqual(event["payload"]["scenarioType"], "OccupancyInArea")
        self.assertEqual(event["payload"]["human"], 7)
        self.assertEqual(event["receivedAtMs"], now)
        self.assertNotIn("hourly", result)

        later = hour + 3_600_000 + 120_000
        with patch.object(self.api, "_table", return_value=table), patch.object(self.api.time, "time", return_value=later / 1000):
            fallback = self.api.query_events({"since": str(later - 90_000), "until": str(later), "limit": "10"})
        self.assertEqual(fallback["events"][0]["serial"], "CAM1")
        self.assertEqual(fallback["events"][0]["payload"]["human"], 7)


class _MemoryTable:
    def __init__(self):
        self.items = {}

    def get_item(self, Key):
        found = self.items.get((Key["pk"], Key["sk"]))
        if not found:
            return {}
        return {"Item": json.loads(json.dumps(found))}

    def put_item(self, Item, ConditionExpression=None, ExpressionAttributeValues=None):
        key = (Item["pk"], Item["sk"])
        current = self.items.get(key)
        if ConditionExpression and "attribute_not_exists" in ConditionExpression and current is not None:
            raise AssertionError("hourly row already exists")
        if ConditionExpression and "version = :v" in ConditionExpression:
            expected = ExpressionAttributeValues[":v"]
            if current is None or current.get("version") != expected:
                raise AssertionError("hourly version conflict")
        self.items[key] = json.loads(json.dumps(Item, default=str))


def _hourly_item(hour, count, serial="CAM1", class_name="Human"):
    return {
        "pk": "h#unused",
        "sk": f"hour#{serial}#dataq/tracker#{class_name}",
        "recordType": "hourly_summary",
        "hourStartMs": hour,
        "serial": serial,
        "topicFamily": "dataq/tracker",
        "class": class_name,
        "count": count,
        "firstSeenMs": hour + 1_000,
        "lastSeenMs": hour + 2_000,
        "maxConfidence": 42,
        "latest": '{"id":"obj"}',
        "sourceTopic": f"dataq/tracker/{serial}",
        "topic": f"aggregate/hourly/dataq/tracker/{serial}",
    }


def _hourly_fields(state):
    return {
        "hourStartMs": state["hourStartMs"],
        "serial": state["serial"],
        "topicFamily": state["topicFamily"],
        "class": state["class"],
        "count": state["count"],
        "firstSeenMs": state["firstSeenMs"],
        "lastSeenMs": state["lastSeenMs"],
        "maxConfidence": state["maxConfidence"],
        "latest": state["latest"],
        "sourceTopic": state["sourceTopic"],
    }


if __name__ == "__main__":
    unittest.main()
