resource "aws_launch_template" "worker" {
  name_prefix = "${local.name_prefix}-worker-"
  key_name    = var.worker_key_name != "" ? var.worker_key_name : null
  user_data = base64encode(templatefile("${path.module}/templates/worker-user-data.sh.tftpl", {
    aws_region            = var.aws_region
    session_table_name    = aws_dynamodb_table.sessions.name
    artifact_bucket       = aws_s3_bucket.artifacts.bucket
    worker_log_group_name = aws_cloudwatch_log_group.worker.name
  }))
  update_default_version = true

  iam_instance_profile {
    name = aws_iam_instance_profile.worker.name
  }

  block_device_mappings {
    device_name = "/dev/sda1"

    ebs {
      volume_size           = var.worker_root_volume_size_gb
      volume_type           = "gp3"
      delete_on_termination = true
      encrypted             = true
    }
  }

  metadata_options {
    http_endpoint               = "enabled"
    http_tokens                 = "required"
    instance_metadata_tags      = "enabled"
    http_put_response_hop_limit = 2
  }

  monitoring {
    enabled = true
  }

  tag_specifications {
    resource_type = "instance"

    tags = {
      Name = "${local.name_prefix}-worker"
    }
  }
}
