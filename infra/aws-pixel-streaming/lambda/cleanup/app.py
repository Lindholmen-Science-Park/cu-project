import os
import time
import uuid
from datetime import datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import boto3
from botocore.exceptions import ClientError


dynamodb = boto3.resource("dynamodb")
ec2 = boto3.client("ec2")

TABLE = dynamodb.Table(os.environ["SESSION_TABLE_NAME"])
IDLE_TIMEOUT_SECONDS = int(os.environ["WORKER_IDLE_TIMEOUT_MINUTES"]) * 60
STALE_TIMEOUT_SECONDS = int(os.environ["STALE_SESSION_TIMEOUT_MINUTES"]) * 60
LAUNCH_TEMPLATE_ID = os.environ["WORKER_LAUNCH_TEMPLATE_ID"]
SUBNET_IDS = [subnet_id for subnet_id in os.environ["WORKER_SUBNET_IDS"].split(",") if subnet_id]
SECURITY_GROUP_IDS = [sg_id for sg_id in os.environ["WORKER_SECURITY_GROUP_IDS"].split(",") if sg_id]
WORKER_AMI_ID = os.environ.get("WORKER_AMI_ID", "")
WORKER_INSTANCE_TYPE = os.environ["WORKER_INSTANCE_TYPE"]
MAX_CONCURRENT_SESSIONS = int(os.environ.get("MAX_CONCURRENT_SESSIONS", "1"))
PROJECT_NAME = os.environ["PROJECT_NAME"]
ENVIRONMENT = os.environ["ENVIRONMENT"]
WARM_POOL_ENABLED = os.environ.get("WARM_POOL_ENABLED", "false").lower() == "true"
WARM_POOL_TARGET_READY = int(os.environ.get("WARM_POOL_TARGET_READY", "0"))
WARM_POOL_START_HOUR = int(os.environ.get("WARM_POOL_START_HOUR", "8"))
WARM_POOL_END_HOUR = int(os.environ.get("WARM_POOL_END_HOUR", "18"))
WARM_POOL_TIMEZONE = os.environ.get("WARM_POOL_TIMEZONE", "Europe/Stockholm")

USER_SESSION_STATUSES = {"starting", "ready", "assigned", "active"}
WARM_SESSION_STATUSES = {"warming", "ready"}
SESSION_TTL_SECONDS = 24 * 60 * 60
CAPACITY_STATUS_SESSION_ID = "__capacity_status__"
CAPACITY_STATUS_TTL_SECONDS = 5 * 60
CAPACITY_ERROR_CODES = {
    "InsufficientInstanceCapacity",
    "InsufficientHostCapacity",
    "InstanceLimitExceeded",
    "MaxSpotInstanceCountExceeded",
    "VcpuLimitExceeded",
}


def handler(_event, _context):
    now = int(time.time())
    terminated = []
    launched = []

    for item in _scan_sessions():
        session_id = item["sessionId"]
        session_type = item.get("sessionType", "user")
        status = item.get("status")
        worker_status = item.get("workerStatus")
        updated_at = int(item.get("updatedAt", item.get("createdAt", now)))
        instance_id = item.get("workerInstanceId")

        should_terminate = False
        reason = None

        if session_type == "warm" and not _warm_pool_in_schedule() and status in WARM_SESSION_STATUSES:
            should_terminate = True
            reason = "warm_pool_outside_schedule"
        elif status == "error" and now - updated_at > STALE_TIMEOUT_SECONDS:
            should_terminate = True
            reason = f"stale_{status}_session"
        elif (
            session_type != "warm"
            and status in {"ready", "assigned", "active"}
            and worker_status in {"ready", "idle"}
            and now - updated_at > IDLE_TIMEOUT_SECONDS
        ):
            should_terminate = True
            reason = "idle_worker"

        if should_terminate and instance_id:
            ec2.terminate_instances(InstanceIds=[instance_id])
            terminated.append({"sessionId": session_id, "instanceId": instance_id, "reason": reason})

        if should_terminate:
            TABLE.update_item(
                Key={"sessionId": session_id},
                UpdateExpression=(
                    "SET #status = :status, workerStatus = :worker_status, "
                    "cleanupReason = :reason, updatedAt = :updated_at"
                ),
                ExpressionAttributeNames={"#status": "status"},
                ExpressionAttributeValues={
                    ":status": "terminating",
                    ":worker_status": "terminating",
                    ":reason": reason,
                    ":updated_at": now,
                },
            )

    if _warm_pool_in_schedule():
        launched = _ensure_warm_pool(now)

    return {"terminated": terminated, "launchedWarmWorkers": launched}


def _ensure_warm_pool(now):
    if not WARM_POOL_ENABLED or WARM_POOL_TARGET_READY <= 0 or not WORKER_AMI_ID or not SUBNET_IDS:
        return []

    counts = _session_counts()
    available_user_slots = max(MAX_CONCURRENT_SESSIONS - counts["activeUserSessions"], 0)
    desired_warm_workers = min(WARM_POOL_TARGET_READY, available_user_slots)
    missing_warm_workers = max(desired_warm_workers - counts["warmWorkers"], 0)
    launched = []

    for _ in range(missing_warm_workers):
        warm_session_id = str(uuid.uuid4())
        try:
            response = _run_worker_instance(warm_session_id, now, worker_role="warm")
        except ClientError as exc:
            error = exc.response.get("Error", {})
            code = error.get("Code", "")
            print(f"Warm worker launch skipped: {error.get('Message', error.get('Code', exc))}")
            if code in CAPACITY_ERROR_CODES or code == "CapacityUnavailable":
                _record_capacity_unavailable(now)
            return launched

        _clear_capacity_unavailable()
        instance = response["Instances"][0]
        TABLE.put_item(
            Item={
                "sessionId": warm_session_id,
                "sessionType": "warm",
                "status": "warming",
                "workerStatus": "starting",
                "workerInstanceId": instance["InstanceId"],
                "createdAt": now,
                "updatedAt": now,
                "expiresAt": now + SESSION_TTL_SECONDS,
            }
        )
        launched.append({"sessionId": warm_session_id, "instanceId": instance["InstanceId"]})

    return launched


def _run_worker_instance(session_id, now, worker_role):
    first_index = now % len(SUBNET_IDS)
    ordered_subnets = SUBNET_IDS[first_index:] + SUBNET_IDS[:first_index]

    for subnet_id in ordered_subnets:
        try:
            return ec2.run_instances(
                LaunchTemplate={"LaunchTemplateId": LAUNCH_TEMPLATE_ID, "Version": "$Latest"},
                MinCount=1,
                MaxCount=1,
                ImageId=WORKER_AMI_ID,
                InstanceType=WORKER_INSTANCE_TYPE,
                NetworkInterfaces=[
                    {
                        "DeviceIndex": 0,
                        "AssociatePublicIpAddress": True,
                        "SubnetId": subnet_id,
                        "Groups": SECURITY_GROUP_IDS,
                    }
                ],
                TagSpecifications=[
                    {
                        "ResourceType": "instance",
                        "Tags": _worker_tags(session_id, worker_role),
                    },
                    {
                        "ResourceType": "volume",
                        "Tags": _worker_tags(session_id, worker_role),
                    },
                ],
            )
        except ClientError as exc:
            error = exc.response.get("Error", {})
            code = error.get("Code", "")
            if code not in CAPACITY_ERROR_CODES:
                raise
            print(f"Worker capacity unavailable in subnet {subnet_id}: {error.get('Message', code)}")

    _record_capacity_unavailable(now)
    raise ClientError(
        {"Error": {"Code": "CapacityUnavailable", "Message": "No configured worker subnet had GPU capacity."}},
        "RunInstances",
    )


def _record_capacity_unavailable(now=None):
    timestamp = int(now or time.time())
    TABLE.put_item(
        Item={
            "sessionId": CAPACITY_STATUS_SESSION_ID,
            "sessionType": "meta",
            "status": "capacity_unavailable",
            "errorType": "capacity_unavailable",
            "updatedAt": timestamp,
            "expiresAt": timestamp + CAPACITY_STATUS_TTL_SECONDS,
        }
    )


def _clear_capacity_unavailable():
    TABLE.delete_item(Key={"sessionId": CAPACITY_STATUS_SESSION_ID})


def _scan_sessions():
    response = TABLE.scan()
    items = response.get("Items", [])

    while "LastEvaluatedKey" in response:
        response = TABLE.scan(ExclusiveStartKey=response["LastEvaluatedKey"])
        items.extend(response.get("Items", []))

    return items


def _session_counts():
    active_user_sessions = 0
    warm_workers = 0

    for item in _scan_sessions():
        session_type = item.get("sessionType", "user")
        status = item.get("status")
        if session_type == "warm" and status in WARM_SESSION_STATUSES:
            warm_workers += 1
        elif session_type == "user" and status in USER_SESSION_STATUSES:
            active_user_sessions += 1

    return {
        "activeUserSessions": active_user_sessions,
        "warmWorkers": warm_workers,
    }


def _warm_pool_in_schedule():
    if not WARM_POOL_ENABLED:
        return False

    try:
        local_time = datetime.now(ZoneInfo(WARM_POOL_TIMEZONE))
    except ZoneInfoNotFoundError:
        local_time = datetime.now(timezone.utc)

    if local_time.weekday() >= 5:
        return False

    if WARM_POOL_START_HOUR == WARM_POOL_END_HOUR:
        return True
    if WARM_POOL_START_HOUR < WARM_POOL_END_HOUR:
        return WARM_POOL_START_HOUR <= local_time.hour < WARM_POOL_END_HOUR
    return local_time.hour >= WARM_POOL_START_HOUR or local_time.hour < WARM_POOL_END_HOUR


def _worker_tags(session_id, worker_role):
    return [
        {"Key": "Name", "Value": f"{PROJECT_NAME}-{ENVIRONMENT}-worker-{session_id[:8]}"},
        {"Key": "Project", "Value": PROJECT_NAME},
        {"Key": "Environment", "Value": ENVIRONMENT},
        {"Key": "ManagedBy", "Value": "terraform"},
        {"Key": "Workload", "Value": "pixel-streaming"},
        {"Key": "SessionId", "Value": session_id},
        {"Key": "WorkerRole", "Value": worker_role},
    ]
