data "archive_file" "broker_lambda" {
  type        = "zip"
  source_dir  = "${path.module}/lambda/broker"
  output_path = "${path.module}/broker.zip"
  excludes    = ["__pycache__", "**/*.pyc", "test_*.py"]
}

data "archive_file" "cleanup_lambda" {
  type        = "zip"
  source_dir  = "${path.module}/lambda/cleanup"
  output_path = "${path.module}/cleanup.zip"
  excludes    = ["__pycache__", "**/*.pyc", "test_*.py"]
}

resource "aws_lambda_function" "broker" {
  function_name    = "${local.name_prefix}-broker"
  role             = aws_iam_role.broker_lambda.arn
  handler          = "app.handler"
  runtime          = "python3.12"
  filename         = data.archive_file.broker_lambda.output_path
  source_code_hash = data.archive_file.broker_lambda.output_base64sha256
  timeout          = 60

  environment {
    variables = merge({
      SESSION_TABLE_NAME        = aws_dynamodb_table.sessions.name
      SHARE_TABLE_NAME          = aws_dynamodb_table.shares.name
      SHARE_PUBLIC_BASE_URL     = local.landing_page_public_url
      WORKER_LAUNCH_TEMPLATE_ID = aws_launch_template.worker.id
      WORKER_SUBNET_IDS         = join(",", length(var.worker_subnet_ids_override) > 0 ? var.worker_subnet_ids_override : aws_subnet.public[*].id)
      WORKER_SECURITY_GROUP_IDS = aws_security_group.worker.id
      WORKER_AMI_ID             = var.worker_ami_id
      WORKER_INSTANCE_TYPE      = var.worker_instance_type
      MAX_CONCURRENT_SESSIONS   = tostring(var.max_concurrent_sessions)
      PROJECT_NAME              = var.project_name
      ENVIRONMENT               = var.environment
      WARM_POOL_ENABLED         = tostring(var.warm_pool_enabled)
      WARM_POOL_TARGET_READY    = tostring(var.warm_pool_target_ready)
      WARM_POOL_START_HOUR      = tostring(var.warm_pool_start_hour)
      WARM_POOL_END_HOUR        = tostring(var.warm_pool_end_hour)
      WARM_POOL_TIMEZONE        = var.warm_pool_timezone
      AI_AGENT_API_URL          = var.ai_agent_api_url
      AI_AGENT_USERNAME         = var.ai_agent_username
      AI_AGENT_PASSWORD         = var.ai_agent_password
      AI_AGENT_TIMEOUT          = tostring(var.ai_agent_timeout)
    }, var.enable_multi_region_workers ? { WORKER_REGIONS_JSON = local.worker_regions_json } : {})
  }

  depends_on = [
    aws_cloudwatch_log_group.broker,
    aws_iam_role_policy.broker_lambda,
  ]
}

resource "aws_lambda_function" "cleanup" {
  function_name    = "${local.name_prefix}-cleanup"
  role             = aws_iam_role.cleanup_lambda.arn
  handler          = "app.handler"
  runtime          = "python3.12"
  filename         = data.archive_file.cleanup_lambda.output_path
  source_code_hash = data.archive_file.cleanup_lambda.output_base64sha256
  timeout          = 180

  environment {
    variables = merge({
      SESSION_TABLE_NAME            = aws_dynamodb_table.sessions.name
      WORKER_IDLE_TIMEOUT_MINUTES   = tostring(var.worker_idle_timeout_minutes)
      WORKER_CLAIM_TIMEOUT_MINUTES  = tostring(var.worker_claim_timeout_minutes)
      STALE_SESSION_TIMEOUT_MINUTES = tostring(var.stale_session_timeout_minutes)
      WORKER_LAUNCH_TEMPLATE_ID     = aws_launch_template.worker.id
      WORKER_SUBNET_IDS             = join(",", length(var.worker_subnet_ids_override) > 0 ? var.worker_subnet_ids_override : aws_subnet.public[*].id)
      WORKER_SECURITY_GROUP_IDS     = aws_security_group.worker.id
      WORKER_AMI_ID                 = var.worker_ami_id
      WORKER_INSTANCE_TYPE          = var.worker_instance_type
      MAX_CONCURRENT_SESSIONS       = tostring(var.max_concurrent_sessions)
      PROJECT_NAME                  = var.project_name
      ENVIRONMENT                   = var.environment
      WARM_POOL_ENABLED             = tostring(var.warm_pool_enabled)
      WARM_POOL_TARGET_READY        = tostring(var.warm_pool_target_ready)
      WARM_POOL_START_HOUR          = tostring(var.warm_pool_start_hour)
      WARM_POOL_END_HOUR            = tostring(var.warm_pool_end_hour)
      WARM_POOL_TIMEZONE            = var.warm_pool_timezone
      WORKER_MAX_LIFETIME_MINUTES   = tostring(var.worker_max_lifetime_minutes)
      WORKER_ORPHAN_GRACE_SECONDS   = tostring(var.worker_orphan_grace_seconds)
      WORKER_SWEEP_REGIONS          = join(",", var.worker_sweep_regions)
      ALERT_TOPIC_ARN               = aws_sns_topic.worker_guard.arn
      CLOUDWATCH_NAMESPACE          = "AccessCity/PixelStreaming"
    }, var.enable_multi_region_workers ? { WORKER_REGIONS_JSON = local.worker_regions_json } : {})
  }

  depends_on = [
    aws_cloudwatch_log_group.cleanup,
    aws_iam_role_policy.cleanup_lambda,
  ]
}

resource "aws_apigatewayv2_api" "broker" {
  name          = "${local.name_prefix}-broker"
  protocol_type = "HTTP"

  cors_configuration {
    allow_headers = ["content-type", "authorization"]
    allow_methods = ["GET", "POST", "DELETE", "OPTIONS"]
    allow_origins = ["*"]
    max_age       = 300
  }
}

resource "aws_apigatewayv2_integration" "broker" {
  api_id                 = aws_apigatewayv2_api.broker.id
  integration_type       = "AWS_PROXY"
  integration_uri        = aws_lambda_function.broker.invoke_arn
  payload_format_version = "2.0"
  timeout_milliseconds   = 30000
}

resource "aws_apigatewayv2_route" "create_session" {
  api_id    = aws_apigatewayv2_api.broker.id
  route_key = "POST /sessions"
  target    = "integrations/${aws_apigatewayv2_integration.broker.id}"
}

resource "aws_apigatewayv2_route" "create_share" {
  api_id    = aws_apigatewayv2_api.broker.id
  route_key = "POST /shares"
  target    = "integrations/${aws_apigatewayv2_integration.broker.id}"
}

resource "aws_apigatewayv2_route" "get_share" {
  api_id    = aws_apigatewayv2_api.broker.id
  route_key = "GET /shares/{shareId}"
  target    = "integrations/${aws_apigatewayv2_integration.broker.id}"
}

resource "aws_apigatewayv2_route" "chat" {
  api_id    = aws_apigatewayv2_api.broker.id
  route_key = "POST /chat"
  target    = "integrations/${aws_apigatewayv2_integration.broker.id}"
}

resource "aws_apigatewayv2_route" "availability" {
  api_id    = aws_apigatewayv2_api.broker.id
  route_key = "GET /availability"
  target    = "integrations/${aws_apigatewayv2_integration.broker.id}"
}

resource "aws_apigatewayv2_route" "get_session" {
  api_id    = aws_apigatewayv2_api.broker.id
  route_key = "GET /sessions/{sessionId}"
  target    = "integrations/${aws_apigatewayv2_integration.broker.id}"
}

resource "aws_apigatewayv2_route" "authorize_session" {
  api_id    = aws_apigatewayv2_api.broker.id
  route_key = "GET /sessions/{sessionId}/authorize"
  target    = "integrations/${aws_apigatewayv2_integration.broker.id}"
}

resource "aws_apigatewayv2_route" "release_session" {
  api_id    = aws_apigatewayv2_api.broker.id
  route_key = "POST /sessions/{sessionId}/release"
  target    = "integrations/${aws_apigatewayv2_integration.broker.id}"
}

resource "aws_apigatewayv2_route" "delete_session" {
  api_id    = aws_apigatewayv2_api.broker.id
  route_key = "DELETE /sessions/{sessionId}"
  target    = "integrations/${aws_apigatewayv2_integration.broker.id}"
}

resource "aws_apigatewayv2_stage" "default" {
  api_id      = aws_apigatewayv2_api.broker.id
  name        = "$default"
  auto_deploy = true
}

resource "aws_lambda_permission" "allow_apigateway_broker" {
  statement_id  = "AllowExecutionFromApiGateway"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.broker.function_name
  principal     = "apigateway.amazonaws.com"
  source_arn    = "${aws_apigatewayv2_api.broker.execution_arn}/*/*"
}

resource "aws_cloudwatch_event_rule" "cleanup" {
  name                = "${local.name_prefix}-cleanup"
  description         = "Terminate stale, idle, expired, and orphaned pixel streaming GPU workers."
  schedule_expression = var.cleanup_schedule_expression
}

resource "aws_cloudwatch_event_target" "cleanup" {
  rule      = aws_cloudwatch_event_rule.cleanup.name
  target_id = "cleanup-lambda"
  arn       = aws_lambda_function.cleanup.arn
}

resource "aws_lambda_permission" "allow_eventbridge_cleanup" {
  statement_id  = "AllowExecutionFromEventBridge"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.cleanup.function_name
  principal     = "events.amazonaws.com"
  source_arn    = aws_cloudwatch_event_rule.cleanup.arn
}
