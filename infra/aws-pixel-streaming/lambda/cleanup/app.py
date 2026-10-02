import json
import os
import time
import uuid
from datetime import datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import boto3
from botocore.exceptions import ClientError

import guard


dynamodb = boto3.resource("dynamodb")
cloudwatch = boto3.client("cloudwatch")
sns = boto3.client("sns")
ec2_clients = {}
WORKER_REGIONS = None

TABLE = dynamodb.Table(os.environ["SESSION_TABLE_NAME"])
IDLE_TIMEOUT_SECONDS = int(os.environ["WORKER_IDLE_TIMEOUT_MINUTES"]) * 60
STALE_TIMEOUT_SECONDS = int(os.environ["STALE_SESSION_TIMEOUT_MINUTES"]) * 60
CLAIM_TIMEOUT_SECONDS = int(os.environ.get("WORKER_CLAIM_TIMEOUT_MINUTES", "3")) * 60
DISCONNECT_RECONNECT_SECONDS = int(os.environ.get("DISCONNECT_RECONNECT_SECONDS", "300"))
MAX_LIFETIME_SECONDS = int(os.environ.get("WORKER_MAX_LIFETIME_MINUTES", "480")) * 60
ORPHAN_GRACE_SECONDS = int(os.environ.get("WORKER_ORPHAN_GRACE_SECONDS", "180"))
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
ALERT_TOPIC_ARN = os.environ.get("ALERT_TOPIC_ARN", "")
CLOUDWATCH_NAMESPACE = os.environ.get("CLOUDWATCH_NAMESPACE", "AccessCity/PixelStreaming")
HOME_REGION = os.environ.get("AWS_REGION") or os.environ.get("AWS_DEFAULT_REGION")
EXTRA_SWEEP_REGIONS = [
    region.strip()
    for region in os.environ.get("WORKER_SWEEP_REGIONS", "eu-central-1").split(",")
    if region.strip()
]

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


def handler(_event, _context):
    now = int(time.time())
    terminated = []
    released = []
    launched = []

    sessions = _scan_sessions()
    for item in sessions:
        session_id = item["sessionId"]
        session_type = item.get("sessionType", "user")
        status = item.get("status")
        instance_id = item.get("workerInstanceId")

        if session_type == "user" and status == "assigned":
            if _release_assigned_to_warm(session_id, now):
                released.append({"sessionId": session_id, "instanceId": instance_id})
            continue

        if guard.session_should_release_disconnected(item, now, DISCONNECT_RECONNECT_SECONDS):
            if _release_disconnected_to_warm(session_id, now, item.get("workerStatus")):
                released.append(
                    {
                        "sessionId": session_id,
                        "instanceId": instance_id,
                        "reason": "disconnect_grace",
                    }
                )
            continue

        reserved_at = item.get("reservedAt")
        if (
            session_type == "warm"
            and status in WARM_SESSION_STATUSES
            and item.get("connectionToken")
            and reserved_at is not None
            and now - int(reserved_at) > CLAIM_TIMEOUT_SECONDS
        ):
            if _unreserve_warm_worker(session_id, now):
                released.append({"sessionId": session_id, "instanceId": instance_id})
            continue

        should_terminate, reason = guard.session_should_terminate(
            item,
            now,
            IDLE_TIMEOUT_SECONDS,
            STALE_TIMEOUT_SECONDS,
            _warm_pool_in_schedule(),
        )
        if not should_terminate:
            continue

        terminate_result = "skipped"
        if instance_id:
            terminate_result = _safe_terminate(item.get("workerRegion"), instance_id)
            terminated.append(
                {
                    "sessionId": session_id,
                    "instanceId": instance_id,
                    "reason": reason,
                    "result": terminate_result,
                }
            )

        item["status"] = "terminating"
        item["workerStatus"] = "terminating"
        if terminate_result in {"not_found", "skipped"} and reason == "retry_terminating":
            TABLE.delete_item(Key={"sessionId": session_id})
            continue
        if reason != "retry_terminating":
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

    swept = _sweep_ec2_workers(sessions, now, terminated)
    terminated.extend(swept)

    if _warm_pool_in_schedule():
        launched = _ensure_warm_pool(now)

    running_count = _publish_guard_metrics(now, terminated)
    _notify_guard_actions(terminated, running_count)

    return {
        "terminated": terminated,
        "releasedToWarm": released,
        "launchedWarmWorkers": launched,
        "runningWorkerCount": running_count,
    }


def _sweep_ec2_workers(sessions, now, already_terminated):
    already_ids = {item.get("instanceId") for item in already_terminated if item.get("instanceId")}
    instances = []
    for region in guard.sweep_regions(HOME_REGION, _worker_regions(), EXTRA_SWEEP_REGIONS):
        for instance in _describe_tagged_workers(region):
            instance["region"] = region
            instances.append(instance)

    decisions = guard.classify_workers(
        instances,
        sessions,
        now,
        ORPHAN_GRACE_SECONDS,
        MAX_LIFETIME_SECONDS,
        MAX_CONCURRENT_SESSIONS,
    )
    swept = []
    for decision in decisions:
        if decision["action"] != "terminate":
            continue
        instance_id = decision["instanceId"]
        if instance_id in already_ids:
            continue
        _safe_terminate(decision.get("region"), instance_id)
        _mark_session_terminating(decision.get("sessionId"), decision["reason"], now)
        swept.append(
            {
                "sessionId": decision.get("sessionId"),
                "instanceId": instance_id,
                "reason": decision["reason"],
                "region": decision.get("region"),
            }
        )
        already_ids.add(instance_id)
    return swept


def _describe_tagged_workers(region):
    client = _ec2_client(region)
    paginator = client.get_paginator("describe_instances")
    filters = [
        {"Name": "tag:Project", "Values": [PROJECT_NAME]},
        {"Name": "tag:Workload", "Values": ["pixel-streaming"]},
        {
            "Name": "instance-state-name",
            "Values": ["pending", "running", "stopping", "stopped", "shutting-down"],
        },
    ]
    instances = []
    try:
        for page in paginator.paginate(Filters=filters):
            for reservation in page.get("Reservations", []):
                instances.extend(reservation.get("Instances", []))
    except ClientError as exc:
        print(f"DescribeInstances failed in {region}: {exc}")
        return []
    return instances


def _safe_terminate(region, instance_id):
    if not instance_id:
        return "skipped"
    try:
        _ec2_client(region).terminate_instances(InstanceIds=[instance_id])
        return "terminated"
    except ClientError as exc:
        code = exc.response.get("Error", {}).get("Code", "")
        if code in {"InvalidInstanceID.NotFound", "InvalidInstanceID.Malformed"}:
            print(f"Terminate skipped for {instance_id} in {region}: {code}")
            return "not_found"
        print(f"Terminate failed for {instance_id} in {region}: {exc}")
        return "failed"


def _mark_session_terminating(session_id, reason, now):
    if not session_id:
        return
    try:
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
    except ClientError as exc:
        print(f"Session mark terminating skipped for {session_id}: {exc}")


def _publish_guard_metrics(now, terminated):
    running_count = 0
    for region in guard.sweep_regions(HOME_REGION, _worker_regions(), EXTRA_SWEEP_REGIONS):
        running_count += sum(
            1
            for instance in _describe_tagged_workers(region)
            if (instance.get("State") or {}).get("Name") in {"pending", "running"}
        )

    reasons = {}
    for item in terminated:
        reasons[item.get("reason") or "unknown"] = reasons.get(item.get("reason") or "unknown", 0) + 1

    metric_data = [
        {
            "MetricName": "RunningWorkerCount",
            "Timestamp": datetime.fromtimestamp(now, tz=timezone.utc),
            "Value": running_count,
            "Unit": "Count",
        },
        {
            "MetricName": "TerminatedWorkerCount",
            "Timestamp": datetime.fromtimestamp(now, tz=timezone.utc),
            "Value": len(terminated),
            "Unit": "Count",
        },
    ]
    for name, metric_name in (
        ("orphan_no_live_session", "OrphanTerminated"),
        ("max_lifetime", "LifetimeTerminated"),
        ("over_capacity", "OverCapacityTerminated"),
    ):
        metric_data.append(
            {
                "MetricName": metric_name,
                "Timestamp": datetime.fromtimestamp(now, tz=timezone.utc),
                "Value": reasons.get(name, 0),
                "Unit": "Count",
            }
        )

    try:
        cloudwatch.put_metric_data(Namespace=CLOUDWATCH_NAMESPACE, MetricData=metric_data)
    except ClientError as exc:
        print(f"CloudWatch metric publish failed: {exc}")
    return running_count


def _notify_guard_actions(terminated, running_count):
    notable = [
        item
        for item in terminated
        if item.get("reason") in {"orphan_no_live_session", "max_lifetime", "over_capacity"}
    ]
    if not notable or not ALERT_TOPIC_ARN:
        return
    lines = [
        f"Pixel streaming GPU guard terminated {len(notable)} worker(s).",
        f"Running tagged workers after sweep: {running_count}.",
        f"Hard cap: {MAX_CONCURRENT_SESSIONS}. Max lifetime minutes: {MAX_LIFETIME_SECONDS // 60}.",
        "",
    ]
    for item in notable:
        lines.append(
            f"- {item.get('instanceId')} {item.get('region') or ''} reason={item.get('reason')} session={item.get('sessionId') or '-'}"
        )
    try:
        sns.publish(
            TopicArn=ALERT_TOPIC_ARN,
            Subject=f"[{PROJECT_NAME}] GPU worker guard terminated {len(notable)} instance(s)",
            Message="\n".join(lines),
        )
    except ClientError as exc:
        print(f"SNS publish failed: {exc}")


def _release_assigned_to_warm(session_id, now):
    try:
        TABLE.update_item(
            Key={"sessionId": session_id},
            UpdateExpression=(
                "SET sessionType = :warm, #status = :ready, workerStatus = :ready, "
                "updatedAt = :now, expiresAt = :expires, releaseReason = :reason "
                "REMOVE connectionToken, assignedAt, reservedAt"
            ),
            ConditionExpression="sessionType = :user AND #status = :assigned",
            ExpressionAttributeNames={"#status": "status"},
            ExpressionAttributeValues={
                ":warm": "warm",
                ":user": "user",
                ":ready": "ready",
                ":assigned": "assigned",
                ":now": now,
                ":expires": now + SESSION_TTL_SECONDS,
                ":reason": "unconfirmed_claim",
            },
        )
        return True
    except ClientError as exc:
        if exc.response.get("Error", {}).get("Code") == "ConditionalCheckFailedException":
            return False
        raise


def _release_disconnected_to_warm(session_id, now, worker_status):
    status = "ready" if worker_status == "ready" else "recycling"
    try:
        TABLE.update_item(
            Key={"sessionId": session_id},
            UpdateExpression=(
                "SET sessionType = :warm, #status = :status, updatedAt = :now, "
                "expiresAt = :expires, releaseReason = :reason "
                "REMOVE connectionToken, assignedAt, reservedAt, disconnectedAt, recycleReason"
            ),
            ConditionExpression=(
                "sessionType = :user AND ("
                "attribute_exists(disconnectedAt) OR recycleReason = :disconnect"
                ")"
            ),
            ExpressionAttributeNames={"#status": "status"},
            ExpressionAttributeValues={
                ":warm": "warm",
                ":user": "user",
                ":status": status,
                ":now": now,
                ":expires": now + SESSION_TTL_SECONDS,
                ":reason": "disconnect_grace",
                ":disconnect": "client_disconnect",
            },
        )
        return True
    except ClientError as exc:
        if exc.response.get("Error", {}).get("Code") == "ConditionalCheckFailedException":
            return False
        raise


def _unreserve_warm_worker(session_id, now):
    try:
        TABLE.update_item(
            Key={"sessionId": session_id},
            UpdateExpression=(
                "SET updatedAt = :now, releaseReason = :reason "
                "REMOVE connectionToken, reservedAt, assignedAt"
            ),
            ConditionExpression="sessionType = :warm AND attribute_exists(connectionToken)",
            ExpressionAttributeValues={
                ":warm": "warm",
                ":now": now,
                ":reason": "unconfirmed_claim",
            },
        )
        return True
    except ClientError as exc:
        if exc.response.get("Error", {}).get("Code") == "ConditionalCheckFailedException":
            return False
        raise


def _ensure_warm_pool(now):
    if not WARM_POOL_ENABLED or WARM_POOL_TARGET_READY <= 0 or not _worker_regions():
        return []

    counts = _session_counts()
    available_user_slots = max(MAX_CONCURRENT_SESSIONS - counts["occupiedSessions"], 0)
    desired_warm_workers = min(WARM_POOL_TARGET_READY, available_user_slots)
    missing_warm_workers = max(desired_warm_workers - counts["warmWorkers"], 0)
    launched = []

    for _ in range(missing_warm_workers):
        warm_session_id = str(uuid.uuid4())
        try:
            response, worker_region = _run_worker_instance(warm_session_id, now, worker_role="warm")
        except ClientError as exc:
            error = exc.response.get("Error", {})
            code = error.get("Code", "")
            print(f"Warm worker launch skipped: {error.get('Message', error.get('Code', exc))}")
            if code in RETRYABLE_LAUNCH_ERROR_CODES or code == "CapacityUnavailable":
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
                "workerRegion": worker_region["region"],
                "createdAt": now,
                "updatedAt": now,
                "expiresAt": now + SESSION_TTL_SECONDS,
            }
        )
        launched.append(
            {
                "sessionId": warm_session_id,
                "instanceId": instance["InstanceId"],
                "workerRegion": worker_region["region"],
            }
        )

    return launched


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

    _record_capacity_unavailable(now)
    raise ClientError(
        {"Error": {"Code": "CapacityUnavailable", "Message": "No configured worker region had GPU capacity."}},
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
    reserved_workers = 0
    warm_workers = 0

    for item in _scan_sessions():
        session_type = item.get("sessionType", "user")
        status = item.get("status")
        reserved = bool(item.get("connectionToken"))
        if session_type == "warm" and status in WARM_SESSION_STATUSES:
            warm_workers += 1
            if reserved:
                reserved_workers += 1
        elif session_type == "user" and status == "assigned":
            reserved_workers += 1
        elif session_type == "user" and status in USER_SESSION_STATUSES:
            active_user_sessions += 1

    return {
        "activeUserSessions": active_user_sessions,
        "occupiedSessions": active_user_sessions + reserved_workers,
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
                "region": HOME_REGION,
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
    ec2_region = region or HOME_REGION
    if ec2_region not in ec2_clients:
        ec2_clients[ec2_region] = boto3.client("ec2", region_name=ec2_region)
    return ec2_clients[ec2_region]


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
