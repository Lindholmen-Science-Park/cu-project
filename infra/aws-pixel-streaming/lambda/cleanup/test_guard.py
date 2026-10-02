import unittest
from datetime import datetime, timezone

import guard


NOW = 1_789_200_000  # 2026-09-16 roughly


def instance(instance_id, age_seconds, state="running", session_id=None, region="eu-north-1"):
    return {
        "InstanceId": instance_id,
        "State": {"Name": state},
        "LaunchTime": datetime.fromtimestamp(NOW - age_seconds, tz=timezone.utc),
        "region": region,
        "Tags": [{"Key": "SessionId", "Value": session_id or instance_id}],
    }


class GuardTests(unittest.TestCase):
    def test_orphan_without_session_is_terminated(self):
        decisions = guard.classify_workers(
            [instance("i-orphan", 6 * 24 * 3600)],
            sessions=[],
            now=NOW,
            orphan_grace_seconds=180,
            max_lifetime_seconds=4 * 3600,
            max_running_workers=1,
        )
        self.assertEqual(decisions[0]["action"], "terminate")
        self.assertEqual(decisions[0]["reason"], "max_lifetime")

    def test_ttl_deleted_session_is_still_terminated_as_orphan(self):
        decisions = guard.classify_workers(
            [instance("i-orphan", 20 * 60)],
            sessions=[{"sessionId": "other", "status": "terminating", "workerInstanceId": "i-old"}],
            now=NOW,
            orphan_grace_seconds=180,
            max_lifetime_seconds=4 * 3600,
            max_running_workers=3,
        )
        self.assertEqual(decisions[0]["reason"], "orphan_no_live_session")

    def test_new_instance_without_row_gets_grace(self):
        decisions = guard.classify_workers(
            [instance("i-new", 60)],
            sessions=[],
            now=NOW,
            orphan_grace_seconds=180,
            max_lifetime_seconds=4 * 3600,
            max_running_workers=1,
        )
        self.assertEqual(decisions[0]["action"], "keep")
        self.assertEqual(decisions[0]["reason"], "orphan_grace")

    def test_live_session_is_kept_inside_lifetime(self):
        decisions = guard.classify_workers(
            [instance("i-live", 30 * 60, session_id="s1")],
            sessions=[{"sessionId": "s1", "status": "active", "workerInstanceId": "i-live"}],
            now=NOW,
            orphan_grace_seconds=180,
            max_lifetime_seconds=4 * 3600,
            max_running_workers=1,
        )
        self.assertEqual(decisions[0]["action"], "keep")
        self.assertIsNone(decisions[0]["reason"])

    def test_terminating_session_does_not_protect_instance(self):
        live = guard.live_instances_from_sessions(
            [{"sessionId": "s1", "status": "terminating", "workerInstanceId": "i-1"}]
        )
        self.assertEqual(live, {})

    def test_max_lifetime_kills_even_active_sessions(self):
        decisions = guard.classify_workers(
            [instance("i-live", 5 * 3600, session_id="s1")],
            sessions=[{"sessionId": "s1", "status": "active", "workerInstanceId": "i-live"}],
            now=NOW,
            orphan_grace_seconds=180,
            max_lifetime_seconds=4 * 3600,
            max_running_workers=3,
        )
        self.assertEqual(decisions[0]["reason"], "max_lifetime")

    def test_over_capacity_kills_oldest_keepers(self):
        instances = [
            instance("i-old", 50 * 60, session_id="a"),
            instance("i-mid", 20 * 60, session_id="b"),
            instance("i-new", 5 * 60, session_id="c"),
        ]
        sessions = [
            {"sessionId": "a", "status": "active", "workerInstanceId": "i-old"},
            {"sessionId": "b", "status": "active", "workerInstanceId": "i-mid"},
            {"sessionId": "c", "status": "starting", "workerInstanceId": "i-new"},
        ]
        decisions = guard.classify_workers(
            instances,
            sessions,
            now=NOW,
            orphan_grace_seconds=180,
            max_lifetime_seconds=4 * 3600,
            max_running_workers=1,
        )
        by_id = {item["instanceId"]: item for item in decisions}
        self.assertEqual(by_id["i-old"]["reason"], "over_capacity")
        self.assertEqual(by_id["i-mid"]["reason"], "over_capacity")
        self.assertEqual(by_id["i-new"]["action"], "keep")

    def test_over_capacity_prefers_killing_unconfirmed_grace_workers(self):
        instances = [
            instance("i-live", 30 * 60, session_id="live"),
            instance("i-grace", 60),
        ]
        sessions = [{"sessionId": "live", "status": "active", "workerInstanceId": "i-live"}]
        decisions = guard.classify_workers(
            instances,
            sessions,
            now=NOW,
            orphan_grace_seconds=180,
            max_lifetime_seconds=4 * 3600,
            max_running_workers=1,
        )
        by_id = {item["instanceId"]: item for item in decisions}
        self.assertEqual(by_id["i-live"]["action"], "keep")
        self.assertEqual(by_id["i-grace"]["reason"], "over_capacity")

    def test_shutting_down_is_skipped(self):
        action, reason = guard.classify_instance(
            instance("i-x", 3600, state="shutting-down"),
            live_sessions={},
            now=NOW,
            orphan_grace_seconds=180,
            max_lifetime_seconds=4 * 3600,
        )
        self.assertEqual(action, "skip")
        self.assertIsNone(reason)

    def test_sweep_regions_include_historical_leftovers(self):
        regions = guard.sweep_regions(
            "eu-north-1",
            [{"region": "eu-west-1"}],
            ["eu-central-1", "eu-north-1"],
        )
        self.assertEqual(regions, ["eu-north-1", "eu-west-1", "eu-central-1"])

    def test_stale_starting_session_is_terminated(self):
        should, reason = guard.session_should_terminate(
            {
                "sessionType": "user",
                "status": "starting",
                "workerInstanceId": "i-1",
                "createdAt": NOW - 31 * 60,
                "updatedAt": NOW - 5 * 60,
            },
            now=NOW,
            idle_timeout_seconds=10 * 60,
            stale_timeout_seconds=30 * 60,
            warm_pool_in_schedule=False,
        )
        self.assertTrue(should)
        self.assertEqual(reason, "stale_starting_session")

    def test_retry_already_terminating_session(self):
        should, reason = guard.session_should_terminate(
            {"status": "terminating", "workerInstanceId": "i-1"},
            now=NOW,
            idle_timeout_seconds=10 * 60,
            stale_timeout_seconds=30 * 60,
            warm_pool_in_schedule=True,
        )
        self.assertTrue(should)
        self.assertEqual(reason, "retry_terminating")

    def test_disconnect_grace_keeps_the_same_viewer_for_five_minutes(self):
        item = {
            "sessionType": "user",
            "status": "active",
            "workerStatus": "ready",
            "disconnectedAt": NOW - 4 * 60,
            "updatedAt": NOW - 4 * 60,
        }
        self.assertFalse(guard.session_should_release_disconnected(item, NOW, 5 * 60))

    def test_disconnect_grace_releases_after_five_minutes(self):
        item = {
            "sessionType": "user",
            "status": "recycling",
            "workerStatus": "restarting",
            "disconnectedAt": NOW - 5 * 60 - 1,
        }
        self.assertTrue(guard.session_should_release_disconnected(item, NOW, 5 * 60))

    def test_connected_session_is_not_a_disconnect_release(self):
        item = {
            "sessionType": "user",
            "status": "active",
            "workerStatus": "ready",
            "updatedAt": NOW - 3 * 3600,
            "lastAuthorizedAt": NOW - 3 * 3600,
        }
        self.assertFalse(guard.session_should_release_disconnected(item, NOW, 5 * 60))

    def test_legacy_disconnect_without_stamp_uses_updated_at(self):
        stale = {
            "sessionType": "user",
            "status": "active",
            "recycleReason": "client_disconnect",
            "updatedAt": NOW - 6 * 60,
            "lastAuthorizedAt": NOW - 10 * 60,
        }
        reconnected = dict(stale, lastAuthorizedAt=NOW - 6 * 60)
        self.assertTrue(guard.session_should_release_disconnected(stale, NOW, 5 * 60))
        self.assertFalse(guard.session_should_release_disconnected(reconnected, NOW, 5 * 60))

    def test_terminating_row_without_instance_is_still_swept(self):
        should, reason = guard.session_should_terminate(
            {"status": "terminating"},
            now=NOW,
            idle_timeout_seconds=10 * 60,
            stale_timeout_seconds=30 * 60,
            warm_pool_in_schedule=True,
        )
        self.assertTrue(should)
        self.assertEqual(reason, "retry_terminating")


if __name__ == "__main__":
    unittest.main()
