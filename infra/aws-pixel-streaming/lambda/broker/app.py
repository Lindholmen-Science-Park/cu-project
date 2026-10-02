import json
import os
import secrets
import time
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import boto3
from botocore.exceptions import ClientError

from chat_proxy import proxy_chat


dynamodb = boto3.resource("dynamodb")
ec2_clients = {}

TABLE = dynamodb.Table(os.environ["SESSION_TABLE_NAME"])
SHARE_TABLE_NAME = os.environ.get("SHARE_TABLE_NAME", "")
SHARE_TABLE = dynamodb.Table(SHARE_TABLE_NAME) if SHARE_TABLE_NAME else None
SHARE_EXPIRY_SECONDS = {
    "24h": 24 * 60 * 60,
    "7d": 7 * 24 * 60 * 60,
    "30d": 30 * 24 * 60 * 60,
}
LAUNCH_TEMPLATE_ID = os.environ["WORKER_LAUNCH_TEMPLATE_ID"]
SUBNET_IDS = [subnet_id for subnet_id in os.environ["WORKER_SUBNET_IDS"].split(",") if subnet_id]
SECURITY_GROUP_IDS = [sg_id for sg_id in os.environ["WORKER_SECURITY_GROUP_IDS"].split(",") if sg_id]
WORKER_AMI_ID = os.environ.get("WORKER_AMI_ID", "")
WORKER_INSTANCE_TYPE = os.environ["WORKER_INSTANCE_TYPE"]
WORKER_REGIONS = None
MAX_CONCURRENT_SESSIONS = int(os.environ.get("MAX_CONCURRENT_SESSIONS", "1"))
PROJECT_NAME = os.environ["PROJECT_NAME"]
ENVIRONMENT = os.environ["ENVIRONMENT"]
WARM_POOL_ENABLED = os.environ.get("WARM_POOL_ENABLED", "false").lower() == "true"
WARM_POOL_TARGET_READY = int(os.environ.get("WARM_POOL_TARGET_READY", "0"))
WARM_POOL_START_HOUR = int(os.environ.get("WARM_POOL_START_HOUR", "8"))
WARM_POOL_END_HOUR = int(os.environ.get("WARM_POOL_END_HOUR", "18"))
WARM_POOL_TIMEZONE = os.environ.get("WARM_POOL_TIMEZONE", "Europe/Stockholm")

USER_SESSION_STATUSES = {"starting", "ready", "active"}
WARM_SESSION_STATUSES = {"warming", "ready"}
SESSION_TTL_SECONDS = 24 * 60 * 60
CAPACITY_STATUS_SESSION_ID = "__capacity_status__"
CAPACITY_STATUS_TTL_SECONDS = 5 * 60
CAPACITY_ERROR_CODES = {
    "InsufficientInstanceCapacity",
    "InsufficientHostCapacity",
}
QUOTA_ERROR_CODES = {
    "InstanceLimitExceeded",
    "MaxSpotInstanceCountExceeded",
    "VcpuLimitExceeded",
}
RETRYABLE_LAUNCH_ERROR_CODES = CAPACITY_ERROR_CODES | QUOTA_ERROR_CODES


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
        if method == "GET" and path.startswith("/sessions/") and path.endswith("/authorize"):
            session_id = path.split("/")[2]
            return authorize_session(session_id, event.get("queryStringParameters") or {})
        if method == "GET" and path.startswith("/sessions/"):
            return _json_response(200, get_session(path.rsplit("/", 1)[-1]))
        if method == "POST" and path.startswith("/sessions/") and path.endswith("/release"):
            session_id = path.split("/")[2]
            return release_session_to_warm(session_id, event.get("queryStringParameters") or {})
        if method == "DELETE" and path.startswith("/sessions/"):
            return _json_response(202, delete_session(path.rsplit("/", 1)[-1]))
        if method == "POST" and path == "/shares":
            return _json_response(200, create_share(_parse_json_body(event)))
        if method == "GET" and path.startswith("/shares/"):
            payload = get_share(path.rsplit("/", 1)[-1])
            if payload is None:
                return _json_response(404, {"message": "Not found"})
            return _json_response(200, payload)
        if method == "POST" and path == "/chat":
            status, payload = proxy_chat(_parse_json_body(event))
            return _json_response(status, payload)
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


def _parse_json_body(event):
    raw = event.get("body") or "{}"
    if event.get("isBase64Encoded"):
        import base64

        raw = base64.b64decode(raw).decode("utf-8")
    try:
        data = json.loads(raw)
    except (TypeError, json.JSONDecodeError) as exc:
        raise ValueError("invalid json") from exc
    if not isinstance(data, dict):
        raise ValueError("invalid json")
    return data


def create_share(body):
    if SHARE_TABLE is None:
        raise ValueError("share table is not configured")
    expiry = str(body.get("expiry") or "7d")
    seconds = SHARE_EXPIRY_SECONDS.get(expiry)
    bundle = body.get("bundle")
    if not seconds:
        raise ValueError("invalid expiry")
    if not isinstance(bundle, dict) or bundle.get("v") != 1:
        raise ValueError("invalid bundle")
    share_id = str(uuid.uuid4())
    now = int(time.time())
    expires_at = now + seconds
    SHARE_TABLE.put_item(
        Item={
            "shareId": share_id,
            "bundle": bundle,
            "expiresAt": expires_at,
            "createdAt": now,
        }
    )
    return {"shareId": share_id, "expiresAt": expires_at}


def get_share(share_id):
    if SHARE_TABLE is None or not share_id:
        return None
    item = SHARE_TABLE.get_item(Key={"shareId": share_id}).get("Item")
    if not item:
        return None
    expires_at = int(item.get("expiresAt") or 0)
    if expires_at and int(time.time()) > expires_at:
        return None
    return {"bundle": item.get("bundle"), "expiresAt": expires_at}


def create_session():
    if not _worker_regions():
        raise ValueError("worker_ami_id is not configured")

    availability = get_availability()
    if not availability["available"]:
        raise ServiceUnavailableError(
            availability.get("message")
            or "The streaming service is currently unavailable. Please try again later.",
            error_type=availability.get("errorType", "service_unavailable"),
        )

    now = int(time.time())
    connection_token = _new_connection_token()
    warm_session = _claim_warm_worker(now)
    if warm_session:
        _clear_capacity_unavailable()
        return warm_session

    if _capacity_recently_unavailable():
        raise ServiceUnavailableError(
            "Cloud streaming capacity is temporarily unavailable in the configured AWS regions. Please try again later.",
            error_type="capacity_unavailable",
        )

    session_id = str(uuid.uuid4())
    response, worker_region = _run_worker_instance(session_id, now, worker_role="user")
    instance = response["Instances"][0]
    _clear_capacity_unavailable()

    TABLE.put_item(
        Item={
            "sessionId": session_id,
            "sessionType": "user",
            "status": "starting",
            "workerStatus": "starting",
            "workerInstanceId": instance["InstanceId"],
            "workerRegion": worker_region["region"],
            "connectionToken": connection_token,
            "sessionGeneration": 1,
            "createdAt": now,
            "updatedAt": now,
            "expiresAt": now + SESSION_TTL_SECONDS,
        }
    )

    _ensure_warm_pool(now)

    return {
        "sessionId": session_id,
        "status": "starting",
        "workerInstanceId": instance["InstanceId"],
        "workerRegion": worker_region["region"],
        "connectionToken": connection_token,
        "sessionGeneration": 1,
    }


def _claim_warm_worker(now):
    items = _scan_sessions()
    claimed = _claim_warm_from_candidates(now, items, require_unreserved=True)
    if claimed:
        return claimed
    return _claim_warm_from_candidates(now, items, require_unreserved=False)


def _claim_warm_from_candidates(now, items, require_unreserved):
    for claim_status in ("ready",):
        for item in items:
            if item.get("sessionType") != "warm" or item.get("status") != claim_status:
                continue
            if claim_status == "ready" and (
                item.get("workerStatus") != "ready" or not item.get("publicIp")
            ):
                continue
            if claim_status == "warming" and not item.get("workerInstanceId"):
                continue
            if require_unreserved and item.get("connectionToken"):
                continue
            if not require_unreserved and not item.get("connectionToken"):
                continue

            try:
                session_generation = int(item.get("sessionGeneration", 0)) + 1
                condition = "sessionType = :warm_type AND #status = :claim_status"
                if require_unreserved:
                    condition += " AND attribute_not_exists(connectionToken)"
                response = TABLE.update_item(
                    Key={"sessionId": item["sessionId"]},
                    UpdateExpression=(
                        "SET connectionToken = :connection_token, reservedAt = :now, "
                        "updatedAt = :now, expiresAt = :expires_at, "
                        "sessionGeneration = :session_generation "
                        "REMOVE assignedAt"
                    ),
                    ConditionExpression=condition,
                    ExpressionAttributeNames={"#status": "status"},
                    ExpressionAttributeValues={
                        ":warm_type": "warm",
                        ":claim_status": claim_status,
                        ":connection_token": _new_connection_token(),
                        ":session_generation": session_generation,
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
    for worker_region in _worker_regions():
        subnet_ids = worker_region["subnetIds"]
        first_index = now % len(subnet_ids)
        ordered_subnets = subnet_ids[first_index:] + subnet_ids[:first_index]

        for subnet_id in ordered_subnets:
            try:
                response = _ec2_client(worker_region["region"]).run_instances(
                    LaunchTemplate={
                        "LaunchTemplateId": worker_region["launchTemplateId"],
                        "Version": "$Latest",
                    },
                    MinCount=1,
                    MaxCount=1,
                    ImageId=worker_region["amiId"],
                    InstanceType=worker_region["instanceType"],
                    NetworkInterfaces=[
                        {
                            "DeviceIndex": 0,
                            "AssociatePublicIpAddress": True,
                            "SubnetId": subnet_id,
                            "Groups": worker_region["securityGroupIds"],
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
                return response, worker_region
            except ClientError as exc:
                error = exc.response.get("Error", {})
                code = error.get("Code", "")
                if code not in RETRYABLE_LAUNCH_ERROR_CODES:
                    raise
                error_type = "quota" if code in QUOTA_ERROR_CODES else "capacity"
                print(
                    f"Worker {error_type} unavailable in region {worker_region['region']} "
                    f"subnet {subnet_id}: {error.get('Message', code)}"
                )

    _record_capacity_unavailable()
    raise ServiceUnavailableError(
        "Cloud streaming capacity is temporarily unavailable in the configured AWS regions. Please try again later.",
        error_type="capacity_unavailable",
    )


def get_availability():
    counts = _session_counts()
    active_count = counts["activeUserSessions"]
    available_slots = max(MAX_CONCURRENT_SESSIONS - counts["occupiedSessions"], 0)
    worker_configured = bool(_worker_regions())
    has_ready_warm = counts["readyWarmWorkers"] > 0
    capacity_blocked = _capacity_recently_unavailable() and not has_ready_warm

    payload = {
        "available": worker_configured and (has_ready_warm or (available_slots > 0 and not capacity_blocked)),
        "activeSessions": active_count,
        "availableSlots": available_slots,
        "maxConcurrentSessions": MAX_CONCURRENT_SESSIONS,
        "workerConfigured": worker_configured,
        "readyWarmWorkers": counts["readyWarmWorkers"],
        "warmPoolEnabled": WARM_POOL_ENABLED,
        "warmPoolInSchedule": _warm_pool_in_schedule(),
    }

    if capacity_blocked:
        payload["errorType"] = "capacity_unavailable"
        payload["message"] = (
            "Cloud streaming capacity is temporarily unavailable in the configured AWS regions. "
            "Please try again later."
        )

    return payload


def get_session(session_id):
    response = TABLE.get_item(Key={"sessionId": session_id})
    item = response.get("Item")
    if not item:
        raise ValueError("session not found")
    return _to_jsonable(item)


def authorize_session(session_id, query):
    response = TABLE.get_item(Key={"sessionId": session_id})
    item = response.get("Item")
    if not item:
        return _json_response(403, {"authorized": False, "message": "session not found"})

    expected_token = item.get("connectionToken")
    expected_generation = str(_to_jsonable(item.get("sessionGeneration", "")))
    expected_server = item.get("publicIp")
    expected_port = str(_to_jsonable(item.get("signalingPort", "")))

    session_type = item.get("sessionType")
    status = item.get("status")
    lease_ok = bool(expected_token) and query.get("connectionToken") == expected_token
    identity_ok = (
        query.get("generation") == expected_generation
        and query.get("server") == expected_server
        and query.get("signalingPort") == expected_port
    )
    reserved_warm = session_type == "warm" and status in WARM_SESSION_STATUSES and lease_ok
    user_lease = session_type == "user" and status in USER_SESSION_STATUSES and lease_ok
    leftover_assigned = session_type == "user" and status == "assigned" and lease_ok

    if not identity_ok or not (reserved_warm or user_lease or leftover_assigned):
        return _json_response(403, {"authorized": False, "message": "invalid session lease"})

    now = int(time.time())
    try:
        TABLE.update_item(
            Key={"sessionId": session_id},
            UpdateExpression=(
                "SET sessionType = :user, #status = :active, lastAuthorizedAt = :now, "
                "updatedAt = :now REMOVE reservedAt, assignedAt, disconnectedAt, recycleReason"
            ),
            ConditionExpression="connectionToken = :token",
            ExpressionAttributeNames={"#status": "status"},
            ExpressionAttributeValues={
                ":user": "user",
                ":active": "active",
                ":token": expected_token,
                ":now": now,
            },
        )
    except ClientError as exc:
        if exc.response.get("Error", {}).get("Code") == "ConditionalCheckFailedException":
            return _json_response(403, {"authorized": False, "message": "invalid session lease"})
        raise

    worker_region = item.get("workerRegion") or "eu-north-1"
    return _json_response(
        200,
        {
            "authorized": True,
            "workerRegion": worker_region,
            "publicIp": expected_server,
        },
    )


def release_session_to_warm(session_id, query):
    """Return a viewer's worker to the warm pool without terminating it.

    status stays ready so the machine still counts toward the pool. workerStatus
    is restarting until Kit finishes the disconnect recycle, so the next landing
    page cannot claim a stream that is still tearing down.
    """
    token = str((query or {}).get("connectionToken") or "")
    if not session_id or not token:
        raise ValueError("session lease is required")

    now = int(time.time())
    try:
        TABLE.update_item(
            Key={"sessionId": session_id},
            UpdateExpression=(
                "SET sessionType = :warm, #status = :ready, workerStatus = :restarting, "
                "updatedAt = :now, expiresAt = :expires, releaseReason = :reason "
                "REMOVE connectionToken, assignedAt, reservedAt, disconnectedAt, recycleReason"
            ),
            ConditionExpression="sessionType = :user AND connectionToken = :token",
            ExpressionAttributeNames={"#status": "status"},
            ExpressionAttributeValues={
                ":warm": "warm",
                ":user": "user",
                ":ready": "ready",
                ":restarting": "restarting",
                ":token": token,
                ":now": now,
                ":expires": now + SESSION_TTL_SECONDS,
                ":reason": "user_left",
            },
        )
    except ClientError as exc:
        if exc.response.get("Error", {}).get("Code") != "ConditionalCheckFailedException":
            raise
        item = TABLE.get_item(Key={"sessionId": session_id}).get("Item")
        if item and item.get("sessionType") == "warm" and not item.get("connectionToken"):
            return _json_response(200, {"sessionId": session_id, "sessionType": "warm", "released": True})
        return _json_response(403, {"released": False, "message": "invalid session lease"})

    return _json_response(200, {"sessionId": session_id, "sessionType": "warm", "released": True})


def delete_session(session_id):
    response = TABLE.get_item(Key={"sessionId": session_id})
    item = response.get("Item")
    if not item:
        raise ValueError("session not found")

    instance_id = item.get("workerInstanceId")
    if instance_id:
        _ec2_client(item.get("workerRegion")).terminate_instances(InstanceIds=[instance_id])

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
        or not _worker_regions()
        or not _warm_pool_in_schedule()
    ):
        return

    counts = _session_counts()
    available_user_slots = max(MAX_CONCURRENT_SESSIONS - counts["occupiedSessions"], 0)
    desired_warm_workers = min(WARM_POOL_TARGET_READY, available_user_slots)
    missing_warm_workers = max(desired_warm_workers - counts["warmWorkers"], 0)

    for _ in range(missing_warm_workers):
        warm_session_id = str(uuid.uuid4())
        try:
            response, worker_region = _run_worker_instance(warm_session_id, now, worker_role="warm")
        except ServiceUnavailableError as exc:
            print(f"Warm worker launch skipped: {exc}")
            return

        _clear_capacity_unavailable()
        instance = response["Instances"][0]
        TABLE.put_item(
            Item={
                "sessionId": warm_session_id,
                "sessionType": "warm",
                "status": "warming",
                "workerStatus": "starting",
                "workerInstanceId": instance["InstanceId"],
                "workerRegion": worker_region["region"],
                "createdAt": now,
                "updatedAt": now,
                "expiresAt": now + SESSION_TTL_SECONDS,
            }
        )


def _record_capacity_unavailable():
    now = int(time.time())
    TABLE.put_item(
        Item={
            "sessionId": CAPACITY_STATUS_SESSION_ID,
            "sessionType": "meta",
            "status": "capacity_unavailable",
            "errorType": "capacity_unavailable",
            "updatedAt": now,
            "expiresAt": now + CAPACITY_STATUS_TTL_SECONDS,
        }
    )


def _clear_capacity_unavailable():
    try:
        TABLE.delete_item(Key={"sessionId": CAPACITY_STATUS_SESSION_ID})
    except ClientError as exc:
        print(f"Failed to clear capacity status: {exc}")


def _capacity_recently_unavailable():
    response = TABLE.get_item(Key={"sessionId": CAPACITY_STATUS_SESSION_ID})
    item = response.get("Item")
    if not item or item.get("status") != "capacity_unavailable":
        return False

    now = int(time.time())
    expires_at = int(item.get("expiresAt", 0))
    if expires_at and expires_at <= now:
        return False

    return True


def _warm_pool_in_schedule():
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


def _scan_sessions():
    response = TABLE.scan(
        ProjectionExpression=(
            "sessionId, sessionType, #status, workerStatus, workerInstanceId, workerRegion, "
            "publicIp, signalingPort, mediaPort, sessionGeneration, connectionToken, reservedAt"
        ),
        ExpressionAttributeNames={"#status": "status"},
    )
    items = response.get("Items", [])

    while "LastEvaluatedKey" in response:
        response = TABLE.scan(
            ExclusiveStartKey=response["LastEvaluatedKey"],
            ProjectionExpression=(
                "sessionId, sessionType, #status, workerStatus, workerInstanceId, workerRegion, "
                "publicIp, signalingPort, mediaPort, sessionGeneration, connectionToken, reservedAt"
            ),
            ExpressionAttributeNames={"#status": "status"},
        )
        items.extend(response.get("Items", []))

    return items


def _session_counts():
    active_user_sessions = 0
    reserved_workers = 0
    warm_workers = 0
    ready_warm_workers = 0

    for item in _scan_sessions():
        session_type = item.get("sessionType", "user")
        status = item.get("status")
        reserved = bool(item.get("connectionToken"))
        if session_type == "warm" and status in WARM_SESSION_STATUSES:
            warm_workers += 1
            if status == "ready" and item.get("workerStatus") == "ready":
                ready_warm_workers += 1
            if reserved:
                reserved_workers += 1
        elif session_type == "user" and status == "assigned":
            reserved_workers += 1
        elif session_type == "user" and status in USER_SESSION_STATUSES:
            active_user_sessions += 1

    return {
        "activeUserSessions": active_user_sessions,
        "reservedWorkers": reserved_workers,
        "occupiedSessions": active_user_sessions + reserved_workers,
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


def _new_connection_token():
    return secrets.token_urlsafe(32)


def _worker_regions():
    global WORKER_REGIONS
    if WORKER_REGIONS is not None:
        return WORKER_REGIONS

    configured_regions = []
    worker_regions_json = os.environ.get("WORKER_REGIONS_JSON", "").strip()
    if worker_regions_json:
        configured_regions = json.loads(worker_regions_json)
    elif WORKER_AMI_ID and SUBNET_IDS:
        configured_regions = [
            {
                "region": os.environ.get("AWS_REGION") or os.environ.get("AWS_DEFAULT_REGION"),
                "launchTemplateId": LAUNCH_TEMPLATE_ID,
                "amiId": WORKER_AMI_ID,
                "instanceType": WORKER_INSTANCE_TYPE,
                "subnetIds": SUBNET_IDS,
                "securityGroupIds": SECURITY_GROUP_IDS,
            }
        ]

    WORKER_REGIONS = [
        worker_region
        for worker_region in configured_regions
        if worker_region.get("region")
        and worker_region.get("launchTemplateId")
        and worker_region.get("amiId")
        and worker_region.get("instanceType")
        and worker_region.get("subnetIds")
        and worker_region.get("securityGroupIds")
    ]
    return WORKER_REGIONS


def _ec2_client(region):
    ec2_region = region or os.environ.get("AWS_REGION") or os.environ.get("AWS_DEFAULT_REGION")
    if ec2_region not in ec2_clients:
        ec2_clients[ec2_region] = boto3.client("ec2", region_name=ec2_region)
    return ec2_clients[ec2_region]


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
