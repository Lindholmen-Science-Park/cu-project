resource "aws_cloudwatch_log_group" "broker" {
  name              = "/aws/lambda/${local.name_prefix}-broker"
  retention_in_days = 14
}

resource "aws_cloudwatch_log_group" "cleanup" {
  name              = "/aws/lambda/${local.name_prefix}-cleanup"
  retention_in_days = 14
}

resource "aws_cloudwatch_log_group" "worker" {
  name              = "/goteverse/${var.environment}/pixel-streaming-worker"
  retention_in_days = 14
}

resource "aws_budgets_budget" "monthly" {
  count = length(var.budget_alert_emails) > 0 ? 1 : 0

  name         = "${local.name_prefix}-monthly-budget"
  budget_type  = "COST"
  limit_amount = var.monthly_budget_limit_usd
  limit_unit   = "USD"
  time_unit    = "MONTHLY"

  cost_filter {
    name = "TagKeyValue"
    values = [
      format("user:Project$%s", var.project_name),
    ]
  }

  notification {
    comparison_operator        = "GREATER_THAN"
    threshold                  = 80
    threshold_type             = "PERCENTAGE"
    notification_type          = "FORECASTED"
    subscriber_email_addresses = var.budget_alert_emails
  }

  notification {
    comparison_operator        = "GREATER_THAN"
    threshold                  = 100
    threshold_type             = "PERCENTAGE"
    notification_type          = "ACTUAL"
    subscriber_email_addresses = var.budget_alert_emails
  }
}

resource "aws_sns_topic" "worker_guard" {
  name = "${local.name_prefix}-worker-guard"
}

resource "aws_sns_topic_subscription" "worker_guard_email" {
  for_each = toset(var.budget_alert_emails)

  topic_arn = aws_sns_topic.worker_guard.arn
  protocol  = "email"
  endpoint  = each.value
}

resource "aws_cloudwatch_metric_alarm" "running_workers" {
  alarm_name          = "${local.name_prefix}-running-workers"
  alarm_description   = "Tagged GPU workers above max_concurrent_sessions. Cleanup should already have terminated extras; this alarm means the guard failed."
  namespace           = "AccessCity/PixelStreaming"
  metric_name         = "RunningWorkerCount"
  statistic           = "Maximum"
  period              = 60
  evaluation_periods  = 5
  threshold           = var.max_concurrent_sessions
  comparison_operator = "GreaterThanThreshold"
  treat_missing_data  = "breaching"
  alarm_actions       = [aws_sns_topic.worker_guard.arn]
  ok_actions          = [aws_sns_topic.worker_guard.arn]
}

resource "aws_cloudwatch_metric_alarm" "cleanup_errors" {
  alarm_name          = "${local.name_prefix}-cleanup-errors"
  alarm_description   = "GPU worker cleanup Lambda is failing; orphaned g6e instances may not be terminated."
  namespace           = "AWS/Lambda"
  metric_name         = "Errors"
  statistic           = "Sum"
  period              = 60
  evaluation_periods  = 3
  threshold           = 0
  comparison_operator = "GreaterThanThreshold"
  treat_missing_data  = "notBreaching"
  dimensions = {
    FunctionName = aws_lambda_function.cleanup.function_name
  }
  alarm_actions = [aws_sns_topic.worker_guard.arn]
}

resource "aws_cloudwatch_metric_alarm" "cleanup_missing" {
  alarm_name          = "${local.name_prefix}-cleanup-missing"
  alarm_description   = "GPU worker cleanup Lambda has not run; orphaned g6e instances will not be swept."
  namespace           = "AWS/Lambda"
  metric_name         = "Invocations"
  statistic           = "Sum"
  period              = 60
  evaluation_periods  = 5
  threshold           = 1
  comparison_operator = "LessThanThreshold"
  treat_missing_data  = "breaching"
  dimensions = {
    FunctionName = aws_lambda_function.cleanup.function_name
  }
  alarm_actions = [aws_sns_topic.worker_guard.arn]
}
