#!/bin/bash
set -euo pipefail

STREAM_LOG="/var/log/goteverse-streaming.log"
SUPERVISOR_LOG="/var/log/goteverse-supervisor.log"
APP_PID_FILE="/run/goteverse-streaming.pid"
READY_PATTERN='(\[stage_core\] loading\.phase: ready|scene\.loaded dispatched)'
DISCONNECT_PATTERN='NVST Error: NVST_R_BUSY'

set -a
. /opt/goteverse/config/worker-runtime.env
[ -f /opt/goteverse/config/worker.env ] && . /opt/goteverse/config/worker.env
set +a

log() {
  echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) $*" | tee -a "$SUPERVISOR_LOG"
}

update_session_ready() {
  NOW=$(date +%s)
  # If a user already holds this session lease, keep connectionToken/generation so
  # CloudFront /speech/v1 and signaling stay authorized across Kit recycles.
  SESSION_TYPE="$(aws dynamodb get-item \
    --region "$AWS_REGION" \
    --table-name "$SESSION_TABLE_NAME" \
    --key "{\"sessionId\":{\"S\":\"$SESSION_ID\"}}" \
    --query 'Item.sessionType.S' \
    --output text 2>/dev/null || true)"
  if [ "$SESSION_TYPE" = "user" ]; then
    aws dynamodb update-item \
      --region "$AWS_REGION" \
      --table-name "$SESSION_TABLE_NAME" \
      --key "{\"sessionId\":{\"S\":\"$SESSION_ID\"}}" \
      --update-expression "SET workerStatus = :worker_status, workerInstanceId = :instance_id, publicIp = :public_ip, signalingPort = :signaling_port, mediaPort = :media_port, updatedAt = :updated_at, expiresAt = :expires_at, #status = :status" \
      --expression-attribute-names '{"#status":"status"}' \
      --expression-attribute-values "{\":instance_id\":{\"S\":\"$INSTANCE_ID\"},\":public_ip\":{\"S\":\"$PUBLIC_IPV4\"},\":status\":{\"S\":\"active\"},\":worker_status\":{\"S\":\"ready\"},\":signaling_port\":{\"N\":\"49100\"},\":media_port\":{\"N\":\"47998\"},\":updated_at\":{\"N\":\"$NOW\"},\":expires_at\":{\"N\":\"$((NOW + 86400))\"}}" >/dev/null
    return
  fi
  aws dynamodb update-item \
    --region "$AWS_REGION" \
    --table-name "$SESSION_TABLE_NAME" \
    --key "{\"sessionId\":{\"S\":\"$SESSION_ID\"}}" \
    --update-expression "SET sessionType = :session_type, #status = :status, workerStatus = :worker_status, workerInstanceId = :instance_id, publicIp = :public_ip, signalingPort = :signaling_port, mediaPort = :media_port, updatedAt = :updated_at, expiresAt = :expires_at REMOVE connectionToken, assignedAt" \
    --expression-attribute-names '{"#status":"status"}' \
    --expression-attribute-values "{\":session_type\":{\"S\":\"warm\"},\":instance_id\":{\"S\":\"$INSTANCE_ID\"},\":public_ip\":{\"S\":\"$PUBLIC_IPV4\"},\":status\":{\"S\":\"ready\"},\":worker_status\":{\"S\":\"ready\"},\":signaling_port\":{\"N\":\"49100\"},\":media_port\":{\"N\":\"47998\"},\":updated_at\":{\"N\":\"$NOW\"},\":expires_at\":{\"N\":\"$((NOW + 86400))\"}}" >/dev/null
}

update_session_recycling() {
  NOW=$(date +%s)
  # Soft-recycle for leased user sessions: clear the single Kit client slot but
  # keep connectionToken/generation so the same viewer URL keeps working.
  SESSION_TYPE="$(aws dynamodb get-item \
    --region "$AWS_REGION" \
    --table-name "$SESSION_TABLE_NAME" \
    --key "{\"sessionId\":{\"S\":\"$SESSION_ID\"}}" \
    --query 'Item.sessionType.S' \
    --output text 2>/dev/null || true)"
  if [ "$SESSION_TYPE" = "user" ]; then
    aws dynamodb update-item \
      --region "$AWS_REGION" \
      --table-name "$SESSION_TABLE_NAME" \
      --key "{\"sessionId\":{\"S\":\"$SESSION_ID\"}}" \
      --update-expression "SET #status = :status, workerStatus = :worker_status, updatedAt = :updated_at, expiresAt = :expires_at, recycleReason = :reason, disconnectedAt = :disconnected_at" \
      --expression-attribute-names '{"#status":"status"}' \
      --expression-attribute-values "{\":status\":{\"S\":\"recycling\"},\":worker_status\":{\"S\":\"restarting\"},\":updated_at\":{\"N\":\"$NOW\"},\":expires_at\":{\"N\":\"$((NOW + 86400))\"},\":reason\":{\"S\":\"client_disconnect\"},\":disconnected_at\":{\"N\":\"$NOW\"}}" >/dev/null
    return
  fi
  # Stay status=ready so the machine still counts as a warm worker, but
  # workerStatus=restarting so nobody claims it until Kit is back.
  aws dynamodb update-item \
    --region "$AWS_REGION" \
    --table-name "$SESSION_TABLE_NAME" \
    --key "{\"sessionId\":{\"S\":\"$SESSION_ID\"}}" \
    --update-expression "SET #status = :status, workerStatus = :worker_status, updatedAt = :updated_at, expiresAt = :expires_at, recycleReason = :reason REMOVE connectionToken, disconnectedAt" \
    --expression-attribute-names '{"#status":"status"}' \
    --expression-attribute-values "{\":status\":{\"S\":\"ready\"},\":worker_status\":{\"S\":\"restarting\"},\":updated_at\":{\"N\":\"$NOW\"},\":expires_at\":{\"N\":\"$((NOW + 86400))\"},\":reason\":{\"S\":\"client_disconnect\"}}" >/dev/null
}

update_session_error() {
  NOW=$(date +%s)
  aws dynamodb update-item \
    --region "$AWS_REGION" \
    --table-name "$SESSION_TABLE_NAME" \
    --key "{\"sessionId\":{\"S\":\"$SESSION_ID\"}}" \
    --update-expression "SET #status = :status, workerStatus = :worker_status, updatedAt = :updated_at, expiresAt = :expires_at" \
    --expression-attribute-names '{"#status":"status"}' \
    --expression-attribute-values "{\":status\":{\"S\":\"error\"},\":worker_status\":{\"S\":\"error\"},\":updated_at\":{\"N\":\"$NOW\"},\":expires_at\":{\"N\":\"$((NOW + 86400))\"}}" >/dev/null
}

start_app() {
  : > "$STREAM_LOG"
  chown ubuntu:ubuntu "$STREAM_LOG"
  # Export worker-runtime.env so start-streaming.sh gets this instance's PUBLIC_IPV4.
  setsid runuser -u ubuntu -- bash -lc 'set -a; . /opt/goteverse/config/worker-runtime.env; [ -f /opt/goteverse/config/worker.env ] && . /opt/goteverse/config/worker.env; set +a; exec /opt/goteverse/start-streaming.sh' >>"$STREAM_LOG" 2>&1 &
  APP_PGID=$!
  echo "$APP_PGID" > "$APP_PID_FILE"
  log "Started Kit app process group $APP_PGID (PUBLIC_IPV4=${PUBLIC_IPV4:-})"
}

stop_app() {
  APP_PGID=$(cat "$APP_PID_FILE" 2>/dev/null || true)
  if [ -z "$APP_PGID" ]; then
    return
  fi

  log "Stopping Kit app process group $APP_PGID"
  kill -TERM -- -$APP_PGID 2>/dev/null || true
  sleep 5
  kill -KILL -- -$APP_PGID 2>/dev/null || true
  rm -f "$APP_PID_FILE"
}

wait_ready() {
  APP_PGID=$(cat "$APP_PID_FILE" 2>/dev/null || true)
  for _ in $(seq 1 900); do
    if grep -Eq "$READY_PATTERN" "$STREAM_LOG"; then
      return 0
    fi
    if [ -n "$APP_PGID" ] && ! kill -0 "$APP_PGID" 2>/dev/null; then
      return 1
    fi
    sleep 2
  done
  return 1
}

wait_disconnect() {
  while IFS= read -r line; do
    case "$line" in
      *"$DISCONNECT_PATTERN"*)
        return 0
        ;;
    esac
  done < <(tail -n0 -F "$STREAM_LOG")
}

if [ ! -x /opt/goteverse/start-streaming.sh ]; then
  log "Missing /opt/goteverse/start-streaming.sh. AMI bootstrap is incomplete."
  update_session_error || true
  exit 1
fi

adopt_existing_app() {
  # Re-attach after a supervisor restart without spawning a second Kit.
  KIT_PID="$(pgrep -n -f './kit/kit ./apps/younite.usd_viewer_streaming_base.kit' || true)"
  if [ -z "$KIT_PID" ]; then
    return 1
  fi
  APP_PGID="$(ps -o pgid= -p "$KIT_PID" | tr -d ' ')"
  if [ -z "$APP_PGID" ]; then
    return 1
  fi
  echo "$APP_PGID" > "$APP_PID_FILE"
  log "Adopting existing Kit pid=$KIT_PID pgid=$APP_PGID"
  return 0
}

while true; do
  if [ "${GOTEVERSE_ADOPT_EXISTING:-0}" = "1" ] && adopt_existing_app; then
    unset GOTEVERSE_ADOPT_EXISTING
    log "Kit app already running; marking worker ready without restart"
    update_session_ready || true
  else
    start_app
    if wait_ready; then
      log "Kit app ready; marking worker warm/ready"
      update_session_ready || true
    else
      log "Streaming app did not report scene readiness within 30 minutes."
      update_session_error || true
      stop_app
      sleep 10
      continue
    fi
  fi

  wait_disconnect
  log "Detected client disconnect; recycling Kit app"
  update_session_recycling || true
  stop_app
  sleep 5
done
