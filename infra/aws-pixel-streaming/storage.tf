resource "aws_s3_bucket" "artifacts" {
  bucket_prefix = local.s3_artifact_bucket_prefix

  force_destroy = false

  tags = {
    Name = "${local.name_prefix}-artifacts"
  }
}

resource "aws_s3_bucket_public_access_block" "artifacts" {
  bucket = aws_s3_bucket.artifacts.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_server_side_encryption_configuration" "artifacts" {
  bucket = aws_s3_bucket.artifacts.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_s3_bucket_versioning" "artifacts" {
  bucket = aws_s3_bucket.artifacts.id

  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_object" "worker_env" {
  bucket = aws_s3_bucket.artifacts.id
  key    = "worker-config/worker.env"
  source = "${path.module}/worker.env"
  etag   = filemd5("${path.module}/worker.env")

  content_type           = "text/plain; charset=utf-8"
  server_side_encryption = "AES256"
}

resource "aws_s3_object" "prepare_worker_runtime" {
  bucket = aws_s3_bucket.artifacts.id
  key    = "worker-config/prepare-worker-runtime.sh"
  source = "${path.module}/worker-config/prepare-worker-runtime.sh"
  etag   = filemd5("${path.module}/worker-config/prepare-worker-runtime.sh")

  content_type           = "text/x-shellscript; charset=utf-8"
  server_side_encryption = "AES256"
}

resource "aws_s3_object" "goteverse_streaming_service" {
  bucket = aws_s3_bucket.artifacts.id
  key    = "worker-config/goteverse-streaming.service"
  source = "${path.module}/worker-config/goteverse-streaming.service"
  etag   = filemd5("${path.module}/worker-config/goteverse-streaming.service")

  content_type           = "text/plain; charset=utf-8"
  server_side_encryption = "AES256"
}

resource "aws_s3_object" "stream_supervisor" {
  bucket = aws_s3_bucket.artifacts.id
  key    = "worker-config/stream-supervisor.sh"
  source = "${path.module}/worker-config/stream-supervisor.sh"
  etag   = filemd5("${path.module}/worker-config/stream-supervisor.sh")

  content_type           = "text/x-shellscript; charset=utf-8"
  server_side_encryption = "AES256"
}

resource "aws_s3_object" "patch_find_data_dir" {
  bucket = aws_s3_bucket.artifacts.id
  key    = "worker-config/patch-find-data-dir.py"
  source = "${path.module}/worker-config/patch-find-data-dir.py"
  etag   = filemd5("${path.module}/worker-config/patch-find-data-dir.py")

  content_type           = "text/x-python; charset=utf-8"
  server_side_encryption = "AES256"
}

resource "aws_s3_object" "patch_start_streaming_public_ip" {
  bucket = aws_s3_bucket.artifacts.id
  key    = "worker-config/patch-start-streaming-public-ip.py"
  source = "${path.module}/worker-config/patch-start-streaming-public-ip.py"
  etag   = filemd5("${path.module}/worker-config/patch-start-streaming-public-ip.py")

  content_type           = "text/x-python; charset=utf-8"
  server_side_encryption = "AES256"
}

resource "aws_dynamodb_table" "sessions" {
  name         = "${local.name_prefix}-sessions"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "sessionId"

  attribute {
    name = "sessionId"
    type = "S"
  }

  attribute {
    name = "workerInstanceId"
    type = "S"
  }

  global_secondary_index {
    name            = "workerInstanceId-index"
    hash_key        = "workerInstanceId"
    projection_type = "ALL"
  }

  point_in_time_recovery {
    enabled = true
  }

  ttl {
    attribute_name = "expiresAt"
    enabled        = true
  }

  server_side_encryption {
    enabled = true
  }

  tags = {
    Name = "${local.name_prefix}-sessions"
  }
}

resource "aws_dynamodb_table" "shares" {
  name         = "${local.name_prefix}-shares"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "shareId"

  attribute {
    name = "shareId"
    type = "S"
  }

  point_in_time_recovery {
    enabled = true
  }

  ttl {
    attribute_name = "expiresAt"
    enabled        = true
  }

  server_side_encryption {
    enabled = true
  }

  tags = {
    Name = "${local.name_prefix}-shares"
  }
}
