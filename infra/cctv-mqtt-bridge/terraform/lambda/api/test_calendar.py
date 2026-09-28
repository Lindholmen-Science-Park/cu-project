import os
import unittest
from unittest.mock import MagicMock, patch

os.environ["TABLE_NAME"] = "test-events"
os.environ["CALENDAR_TABLE_NAME"] = "test-calendar"
os.environ["INGEST_TOKEN"] = "ingest-secret"


class CalendarApiTests(unittest.TestCase):
    def setUp(self):
        import importlib
        import app as api

        importlib.reload(api)
        self.api = api

    def test_calendar_item_is_normalized(self):
        item = self.api._calendar_item(
            {
                "id": "SHL:1",
                "competition": "shl",
                "startsAt": "2026-09-19T13:15:00.000Z",
                "homeTeam": "Frölunda HC",
                "awayTeam": "Växjö Lakers",
                "venue": "Scandinavium",
                "status": "post-game",
            },
            "2026-09-24T10:00:00Z",
        )
        self.assertEqual(item["startsAt"], "2026-09-19T13:15:00Z")
        self.assertEqual(item["competition"], "SHL")
        self.assertTrue(item["sk"].startswith("game#2026-09-19T13:15:00Z#SHL#"))

    def test_calendar_query_filters_competition(self):
        table = MagicMock()
        table.query.return_value = {
            "Items": [
                {"pk": "team#frolunda-home", "sk": "1", "id": "SHL:1", "competition": "SHL"},
                {"pk": "team#frolunda-home", "sk": "2", "id": "CHL:1", "competition": "CHL"},
            ]
        }
        with patch.object(self.api, "_calendar_table", return_value=table):
            result = self.api.query_calendar({"competition": "chl"})
        self.assertEqual(result["count"], 1)
        self.assertEqual(result["games"][0]["id"], "CHL:1")

    def test_forecast_never_contains_live_observations(self):
        with patch.object(self.api, "query_calendar", return_value={"games": [], "count": 0}):
            result = self.api.venue_forecast()
        self.assertEqual(result["status"], "insufficient_data")
        self.assertEqual(result["forecast"], [])
        self.assertNotIn("people", result)
        self.assertNotIn("cameras", result)


if __name__ == "__main__":
    unittest.main()
