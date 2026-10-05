locals {
  name_prefix  = "${var.project_name}-${var.environment}"
  ingest_token = var.ingest_token != "" ? var.ingest_token : random_password.ingest_token[0].result
  read_token   = var.read_token != "" ? var.read_token : local.ingest_token
  ttl_seconds  = var.message_ttl_days * 24 * 60 * 60
}

resource "random_password" "ingest_token" {
  count   = var.ingest_token == "" ? 1 : 0
  length  = 32
  special = false
}

resource "aws_dynamodb_table" "events" {
  name         = "${local.name_prefix}-events"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "pk"
  range_key    = "sk"

  attribute {
    name = "pk"
    type = "S"
  }

  attribute {
    name = "sk"
    type = "S"
  }

  attribute {
    name = "topicKey"
    type = "S"
  }

  global_secondary_index {
    name            = "topic-time"
    hash_key        = "topicKey"
    range_key       = "sk"
    projection_type = "ALL"
  }

  ttl {
    attribute_name = "expiresAt"
    enabled        = true
  }
}

resource "aws_dynamodb_table" "calendar" {
  name         = "${local.name_prefix}-calendar"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "pk"
  range_key    = "sk"

  attribute {
    name = "pk"
    type = "S"
  }

  attribute {
    name = "sk"
    type = "S"
  }

  point_in_time_recovery {
    enabled = true
  }
}

resource "aws_s3_bucket" "archive" {
  bucket_prefix = "goteverse-cctv-mqtt-"
  force_destroy = false
}

resource "aws_s3_bucket_public_access_block" "archive" {
  bucket = aws_s3_bucket.archive.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_server_side_encryption_configuration" "archive" {
  bucket = aws_s3_bucket.archive.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_s3_bucket_lifecycle_configuration" "archive" {
  bucket = aws_s3_bucket.archive.id

  rule {
    id     = "expire-raw-ingest"
    status = "Enabled"

    filter {}

    expiration {
      days = 7
    }
  }
}

data "archive_file" "api_lambda" {
  type        = "zip"
  source_dir  = "${path.module}/lambda/api"
  output_path = "${path.module}/api.zip"
  excludes    = ["__pycache__", "**/*.pyc", "test_*.py"]
}

resource "aws_iam_role" "api_lambda" {
  name = "${local.name_prefix}-api"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "lambda.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

resource "aws_iam_role_policy" "api_lambda" {
  name = "${local.name_prefix}-api"
  role = aws_iam_role.api_lambda.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Action = [
          "logs:CreateLogGroup",
          "logs:CreateLogStream",
          "logs:PutLogEvents",
        ]
        Resource = "*"
      },
      {
        Effect = "Allow"
        Action = [
          "dynamodb:GetItem",
          "dynamodb:PutItem",
          "dynamodb:BatchWriteItem",
          "dynamodb:Query",
        ]
        Resource = [
          aws_dynamodb_table.events.arn,
          "${aws_dynamodb_table.events.arn}/index/*",
          aws_dynamodb_table.calendar.arn,
        ]
      },
      {
        Effect   = "Allow"
        Action   = ["s3:PutObject"]
        Resource = "${aws_s3_bucket.archive.arn}/*"
      },
    ]
  })
}

resource "aws_cloudwatch_log_group" "api" {
  name              = "/aws/lambda/${local.name_prefix}-api"
  retention_in_days = 30
}

resource "aws_lambda_function" "api" {
  function_name    = "${local.name_prefix}-api"
  role             = aws_iam_role.api_lambda.arn
  handler          = "app.handler"
  runtime          = "python3.12"
  filename         = data.archive_file.api_lambda.output_path
  source_code_hash = data.archive_file.api_lambda.output_base64sha256
  timeout          = 30
  memory_size      = 256

  environment {
    variables = {
      TABLE_NAME             = aws_dynamodb_table.events.name
      CALENDAR_TABLE_NAME    = aws_dynamodb_table.calendar.name
      ARCHIVE_BUCKET         = aws_s3_bucket.archive.bucket
      ARCHIVE_RAW_BATCHES    = tostring(var.archive_raw_batches)
      INGEST_TOKEN           = local.ingest_token
      READ_TOKEN             = local.read_token
      TTL_SECONDS            = tostring(local.ttl_seconds)
      SAMPLE_TRACKER_SECONDS = tostring(var.sample_tracker_seconds)
    }
  }

  depends_on = [aws_cloudwatch_log_group.api]
}

resource "aws_apigatewayv2_api" "cctv" {
  name          = "${local.name_prefix}-api"
  protocol_type = "HTTP"

  cors_configuration {
    allow_headers = ["content-type", "authorization", "x-api-key"]
    allow_methods = ["GET", "POST", "OPTIONS"]
    allow_origins = var.cors_allow_origins
    max_age       = 300
  }
}

resource "aws_apigatewayv2_integration" "cctv" {
  api_id                 = aws_apigatewayv2_api.cctv.id
  integration_type       = "AWS_PROXY"
  integration_uri        = aws_lambda_function.api.invoke_arn
  payload_format_version = "2.0"
  timeout_milliseconds   = 29000
}

resource "aws_apigatewayv2_route" "ingest" {
  api_id    = aws_apigatewayv2_api.cctv.id
  route_key = "POST /ingest"
  target    = "integrations/${aws_apigatewayv2_integration.cctv.id}"
}

resource "aws_apigatewayv2_route" "events" {
  api_id    = aws_apigatewayv2_api.cctv.id
  route_key = "GET /events"
  target    = "integrations/${aws_apigatewayv2_integration.cctv.id}"
}

resource "aws_apigatewayv2_route" "calendar" {
  api_id    = aws_apigatewayv2_api.cctv.id
  route_key = "GET /calendar"
  target    = "integrations/${aws_apigatewayv2_integration.cctv.id}"
}

resource "aws_apigatewayv2_route" "calendar_import" {
  api_id    = aws_apigatewayv2_api.cctv.id
  route_key = "POST /calendar/import"
  target    = "integrations/${aws_apigatewayv2_integration.cctv.id}"
}

resource "aws_apigatewayv2_route" "venue_forecast" {
  api_id    = aws_apigatewayv2_api.cctv.id
  route_key = "GET /venue/forecast"
  target    = "integrations/${aws_apigatewayv2_integration.cctv.id}"
}

resource "aws_apigatewayv2_route" "health" {
  api_id    = aws_apigatewayv2_api.cctv.id
  route_key = "GET /health"
  target    = "integrations/${aws_apigatewayv2_integration.cctv.id}"
}

resource "aws_apigatewayv2_stage" "default" {
  api_id      = aws_apigatewayv2_api.cctv.id
  name        = "$default"
  auto_deploy = true
}

resource "aws_lambda_permission" "apigateway" {
  statement_id  = "AllowExecutionFromApiGateway"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.api.function_name
  principal     = "apigateway.amazonaws.com"
  source_arn    = "${aws_apigatewayv2_api.cctv.execution_arn}/*/*"
}
