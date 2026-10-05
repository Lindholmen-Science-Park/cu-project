"""Pure GPU worker cost-guard rules.

Cleanup must not trust DynamoDB as the only source of truth. User sessions used
to expire from the table after one hour while the tagged EC2 worker kept
running, which is how orphaned g6e.xlarge instances survived for days.
"""

from datetime import datetime, timezone


LIVE_SESSION_STATUSES = {
    "starting",
    "assigned",
    "warming",
    "ready",
    "active",
    "recycling",
}
IGNORE_INSTANCE_STATES = {"shutting-down", "terminated"}
SWEEP_INSTANCE_STATES = {"pending", "running", "stopping", "stopped"}
META_SESSION_TYPES = {"meta"}


def live_instances_from_sessions(sessions):
    live = {}
    for item in sessions or []:
        if item.get("sessionType") in META_SESSION_TYPES:
            continue
        instance_id = item.get("workerInstanceId")
        if not instance_id:
            continue
        if item.get("status") in LIVE_SESSION_STATUSES:
            live[instance_id] = item
    return live


def launch_age_seconds(instance, now):
    launch_time = instance.get("LaunchTime")
    if launch_time is None:
        return 0
    if isinstance(launch_time, datetime):
        if launch_time.tzinfo is None:
            launch_time = launch_time.replace(tzinfo=timezone.utc)
        return max(0, int(now - launch_time.timestamp()))
    if isinstance(launch_time, (int, float)):
        return max(0, int(now - launch_time))
    parsed = datetime.fromisoformat(str(launch_time).replace("Z", "+00:00"))
    return max(0, int(now - parsed.timestamp()))


def classify_instance(instance, live_sessions, now, orphan_grace_seconds, max_lifetime_seconds):
    instance_id = instance.get("InstanceId")
    state = (instance.get("State") or {}).get("Name") or instance.get("state")
    if state in IGNORE_INSTANCE_STATES:
        return "skip", None
    if state not in SWEEP_INSTANCE_STATES:
        return "skip", None

    age = launch_age_seconds(instance, now)
    if max_lifetime_seconds > 0 and age > max_lifetime_seconds:
        return "terminate", "max_lifetime"

    if instance_id in live_sessions:
        return "keep", None

    if age < orphan_grace_seconds:
        return "keep", "orphan_grace"

    return "terminate", "orphan_no_live_session"


def apply_capacity_cap(decisions, max_running_workers):
    if max_running_workers < 0:
        return decisions

    keepers = [
        decision
        for decision in decisions
        if decision["action"] == "keep"
        and decision.get("state") in {"pending", "running"}
    ]
    overflow = len(keepers) - max_running_workers
    if overflow <= 0:
        return decisions

    keepers.sort(
        key=lambda item: (
            0 if item.get("reason") == "orphan_grace" else 1,
            item.get("age_seconds", 0) if item.get("reason") == "orphan_grace" else -item.get("age_seconds", 0),
        )
    )
    overflow_ids = {item["instanceId"] for item in keepers[:overflow]}
    capped = []
    for decision in decisions:
        if decision["instanceId"] in overflow_ids and decision["action"] == "keep":
            capped.append(
                {
                    **decision,
                    "action": "terminate",
                    "reason": "over_capacity",
                }
            )
        else:
            capped.append(decision)
    return capped


def classify_workers(
    instances,
    sessions,
    now,
    orphan_grace_seconds,
    max_lifetime_seconds,
    max_running_workers,
):
    live_sessions = live_instances_from_sessions(sessions)
    decisions = []
    for instance in instances:
        action, reason = classify_instance(
            instance,
            live_sessions,
            now,
            orphan_grace_seconds,
            max_lifetime_seconds,
        )
        decisions.append(
            {
                "instanceId": instance.get("InstanceId"),
                "region": instance.get("region"),
                "state": (instance.get("State") or {}).get("Name"),
                "age_seconds": launch_age_seconds(instance, now),
                "sessionId": (instance.get("sessionId") or _tag(instance, "SessionId")),
                "action": action,
                "reason": reason,
            }
        )
    return apply_capacity_cap(decisions, max_running_workers)


def _region_name(value):
    if isinstance(value, dict):
        return value.get("region")
    return value


def sweep_regions(home_region, worker_regions, extra_regions):
    regions = []
    for value in [home_region, *(worker_regions or []), *(extra_regions or [])]:
        region = _region_name(value)
        if region and region not in regions:
            regions.append(region)
    return regions


def session_should_terminate(
    item,
    now,
    idle_timeout_seconds,
    stale_timeout_seconds,
    warm_pool_in_schedule,
):
    session_type = item.get("sessionType", "user")
    status = item.get("status")
    worker_status = item.get("workerStatus")
    created_at = int(item.get("createdAt", item.get("updatedAt", now)))
    updated_at = int(item.get("updatedAt", created_at))

    if session_type in META_SESSION_TYPES:
        return False, None

    if status == "terminating":
        return True, "retry_terminating"

    if session_type == "warm" and not warm_pool_in_schedule and status in {"warming", "ready"}:
        return True, "warm_pool_outside_schedule"

    if status in {"starting", "warming", "error"} and now - created_at > stale_timeout_seconds:
        return True, f"stale_{status}_session"

    if (
        session_type != "warm"
        and status in {"ready", "active", "recycling"}
        and worker_status in {"ready", "idle", "restarting"}
        and now - updated_at > idle_timeout_seconds
    ):
        return True, "idle_worker"

    return False, None


def session_should_release_disconnected(item, now, reconnect_grace_seconds):
    """A viewer who left may reclaim the same URL until the grace ends.

    This is not the idle timeout. A connected session has no disconnect stamp
    and stays until the idle rule. After the grace, the worker returns to the
    warm pool for the next viewer.
    """
    if item.get("sessionType", "user") != "user":
        return False
    if item.get("status") in {"terminating", None}:
        return False

    disconnected_at = item.get("disconnectedAt")
    if disconnected_at is not None:
        return now - int(disconnected_at) > reconnect_grace_seconds

    if item.get("recycleReason") != "client_disconnect":
        return False

    updated_at = int(item.get("updatedAt", 0))
    last_authorized_at = int(item.get("lastAuthorizedAt", 0))
    if not updated_at or last_authorized_at >= updated_at:
        return False
    return now - updated_at > reconnect_grace_seconds


def _tag(instance, key):
    for tag in instance.get("Tags") or []:
        if tag.get("Key") == key:
            return tag.get("Value")
    return None
