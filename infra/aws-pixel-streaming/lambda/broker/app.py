import json
import os
import time
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import boto3
from botocore.exceptions import ClientError


dynamodb = boto3.resource("dynamodb")
ec2 = boto3.client("ec2")

TABLE = dynamodb.Table(os.environ["SESSION_TABLE_NAME"])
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
CAPACITY_ERROR_CODES = {
    "InsufficientInstanceCapacity",
    "InsufficientHostCapacity",
    "InstanceLimitExceeded",
    "MaxSpotInstanceCountExceeded",
    "VcpuLimitExceeded",
}


class ServiceUnavailableError(Exception):
    def __init__(self, message, error_type="service_unavailable"):
        super().__init__(message)
        self.error_type = error_type


def handler(event, _context):
    method = event.get("requestContext", {}).get("http", {}).get("method", "")
    path = event.get("rawPath", "/")

    try:
        if method == "GET" and path == "/availability":
            return _json_response(200, get_availability())
        if method == "POST" and path == "/sessions":
            return _json_response(202, create_session())
        if method == "GET" and path.startswith("/sessions/"):
            return _json_response(200, get_session(path.rsplit("/", 1)[-1]))
        if method == "DELETE" and path.startswith("/sessions/"):
            return _json_response(202, delete_session(path.rsplit("/", 1)[-1]))
        return _json_response(404, {"message": "Not found"})
    except ValueError as exc:
        return _json_response(400, {"message": str(exc)})
    except ServiceUnavailableError as exc:
        return _json_response(503, {
            "message": str(exc),
            "errorType": exc.error_type,
            **get_availability(),
        })
    except Exception as exc:
        print(f"Unhandled broker error: {exc}")
        return _json_response(500, {"message": "Internal server error"})


def create_session():
    if not WORKER_AMI_ID:
        raise ValueError("worker_ami_id is not configured")

    availability = get_availability()
    if not availability["available"]:
        raise ServiceUnavailableError(
            "The streaming service is currently unavailable. Please try again later."
        )

    now = int(time.time())
    warm_session = _claim_warm_worker(now)
    if warm_session:
        _ensure_warm_pool(now)
        return warm_session

    session_id = str(uuid.uuid4())
    response = _run_worker_instance(session_id, now, worker_role="user")
    instance = response["Instances"][0]

    TABLE.put_item(
        Item={
            "sessionId": session_id,
            "sessionType": "user",
            "status": "starting",
            "workerStatus": "starting",
            "workerInstanceId": instance["InstanceId"],
            "createdAt": now,
            "updatedAt": now,
            "expiresAt": now + 3600,
        }
    )

    _ensure_warm_pool(now)

    return {
        "sessionId": session_id,
        "status": "starting",
        "workerInstanceId": instance["InstanceId"],
    }


def _claim_warm_worker(now):
    items = _scan_sessions()
    for claim_status in ("ready", "warming"):
        for item in items:
            if item.get("sessionType") != "warm" or item.get("status") != claim_status:
                continue
            if claim_status == "ready" and (
                item.get("workerStatus") != "ready" or not item.get("publicIp")
            ):
                continue
            if claim_status == "warming" and not item.get("workerInstanceId"):
                continue

            try:
                response = TABLE.update_item(
                    Key={"sessionId": item["sessionId"]},
                    UpdateExpression=(
                        "SET sessionType = :user_type, #status = :assigned, "
                        "assignedAt = :now, updatedAt = :now, expiresAt = :expires_at"
                    ),
                    ConditionExpression=(
                        "sessionType = :warm_type AND #status = :claim_status"
                    ),
                    ExpressionAttributeNames={"#status": "status"},
                    ExpressionAttributeValues={
                        ":user_type": "user",
                        ":warm_type": "warm",
                        ":assigned": "assigned",
                        ":claim_status": claim_status,
                        ":now": now,
                        ":expires_at": now + SESSION_TTL_SECONDS,
                    },
                    ReturnValues="ALL_NEW",
                )
                return _to_jsonable(response["Attributes"])
            except ClientError as exc:
                if exc.response.get("Error", {}).get("Code") != "ConditionalCheckFailedException":
                    raise
    return None


def _run_worker_instance(session_id, now, worker_role):
    if not SUBNET_IDS:
        raise ValueError("worker subnet IDs are not configured")

    first_index = now % len(SUBNET_IDS)
    ordered_subnets = SUBNET_IDS[first_index:] + SUBNET_IDS[:first_index]
    capacity_errors = []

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
            capacity_errors.append({"subnetId": subnet_id, "code": code})

    raise ServiceUnavailableError(
        "Cloud streaming capacity is temporarily unavailable in the configured AWS availability zones. Please try again later.",
        error_type="capacity_unavailable",
    )


def get_availability():
    counts = _session_counts()
    active_count = counts["activeUserSessions"]
    available_slots = max(MAX_CONCURRENT_SESSIONS - active_count, 0)

    return {
        "available": available_slots > 0 and bool(WORKER_AMI_ID),
        "activeSessions": active_count,
        "availableSlots": available_slots,
        "maxConcurrentSessions": MAX_CONCURRENT_SESSIONS,
        "workerConfigured": bool(WORKER_AMI_ID),
        "readyWarmWorkers": counts["readyWarmWorkers"],
        "warmPoolEnabled": WARM_POOL_ENABLED,
        "warmPoolInSchedule": _warm_pool_in_schedule(),
    }


def get_session(session_id):
    response = TABLE.get_item(Key={"sessionId": session_id})
    item = response.get("Item")
    if not item:
        raise ValueError("session not found")
    return _to_jsonable(item)


def delete_session(session_id):
    response = TABLE.get_item(Key={"sessionId": session_id})
    item = response.get("Item")
    if not item:
        raise ValueError("session not found")

    instance_id = item.get("workerInstanceId")
    if instance_id:
        ec2.terminate_instances(InstanceIds=[instance_id])

    now = int(time.time())
    TABLE.update_item(
        Key={"sessionId": session_id},
        UpdateExpression="SET #status = :status, workerStatus = :worker_status, endedAt = :ended_at, updatedAt = :updated_at",
        ExpressionAttributeNames={"#status": "status"},
        ExpressionAttributeValues={
            ":status": "terminating",
            ":worker_status": "terminating",
            ":ended_at": now,
            ":updated_at": now,
        },
    )

    return {"sessionId": session_id, "status": "terminating"}


def _ensure_warm_pool(now):
    if (
        not WARM_POOL_ENABLED
        or WARM_POOL_TARGET_READY <= 0
        or not WORKER_AMI_ID
        or not _warm_pool_in_schedule()
    ):
        return

    counts = _session_counts()
    available_user_slots = max(MAX_CONCURRENT_SESSIONS - counts["activeUserSessions"], 0)
    desired_warm_workers = min(WARM_POOL_TARGET_READY, available_user_slots)
    missing_warm_workers = max(desired_warm_workers - counts["warmWorkers"], 0)

    for _ in range(missing_warm_workers):
        warm_session_id = str(uuid.uuid4())
        try:
            response = _run_worker_instance(warm_session_id, now, worker_role="warm")
        except ServiceUnavailableError as exc:
            print(f"Warm worker launch skipped: {exc}")
            return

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


def _warm_pool_in_schedule():
    try:
        local_hour = datetime.now(ZoneInfo(WARM_POOL_TIMEZONE)).hour
    except ZoneInfoNotFoundError:
        local_hour = datetime.now(timezone.utc).hour

    if WARM_POOL_START_HOUR == WARM_POOL_END_HOUR:
        return True
    if WARM_POOL_START_HOUR < WARM_POOL_END_HOUR:
        return WARM_POOL_START_HOUR <= local_hour < WARM_POOL_END_HOUR
    return local_hour >= WARM_POOL_START_HOUR or local_hour < WARM_POOL_END_HOUR


def _scan_sessions():
    response = TABLE.scan(
        ProjectionExpression=(
            "sessionId, sessionType, #status, workerStatus, workerInstanceId, "
            "publicIp, signalingPort, mediaPort"
        ),
        ExpressionAttributeNames={"#status": "status"},
    )
    items = response.get("Items", [])

    while "LastEvaluatedKey" in response:
        response = TABLE.scan(
            ExclusiveStartKey=response["LastEvaluatedKey"],
            ProjectionExpression=(
                "sessionId, sessionType, #status, workerStatus, workerInstanceId, "
                "publicIp, signalingPort, mediaPort"
            ),
            ExpressionAttributeNames={"#status": "status"},
        )
        items.extend(response.get("Items", []))

    return items


def _session_counts():
    active_user_sessions = 0
    warm_workers = 0
    ready_warm_workers = 0

    for item in _scan_sessions():
        session_type = item.get("sessionType", "user")
        status = item.get("status")
        if session_type == "warm" and status in WARM_SESSION_STATUSES:
            warm_workers += 1
            if status == "ready" and item.get("workerStatus") == "ready":
                ready_warm_workers += 1
        elif session_type == "user" and status in USER_SESSION_STATUSES:
            active_user_sessions += 1

    return {
        "activeUserSessions": active_user_sessions,
        "warmWorkers": warm_workers,
        "readyWarmWorkers": ready_warm_workers,
    }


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


def _json_response(status_code, body):
    return {
        "statusCode": status_code,
        "headers": {
            "Content-Type": "application/json",
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Headers": "content-type",
            "Access-Control-Allow-Methods": "GET,POST,DELETE,OPTIONS",
        },
        "body": json.dumps(_to_jsonable(body)),
    }


def _to_jsonable(value):
    if isinstance(value, list):
        return [_to_jsonable(item) for item in value]
    if isinstance(value, dict):
        return {key: _to_jsonable(item) for key, item in value.items()}
    if isinstance(value, Decimal):
        return int(value) if value % 1 == 0 else float(value)
    return value
