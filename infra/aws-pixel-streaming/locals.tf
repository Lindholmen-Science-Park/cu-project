data "aws_caller_identity" "current" {}

data "aws_availability_zones" "available" {
  state = "available"
}

locals {
  name_prefix               = "${var.project_name}-${var.environment}"
  s3_artifact_bucket_prefix = "${substr(replace(lower(var.project_name), "pixel-streaming", "ps"), 0, 16)}-${substr(lower(var.environment), 0, 8)}-artifacts-"
  s3_landing_bucket_prefix  = "${substr(replace(lower(var.project_name), "pixel-streaming", "ps"), 0, 16)}-${substr(lower(var.environment), 0, 8)}-landing-"
  s3_viewer_bucket_prefix   = "${substr(replace(lower(var.project_name), "pixel-streaming", "ps"), 0, 16)}-${substr(lower(var.environment), 0, 8)}-viewer-"

  common_tags = {
    Project     = var.project_name
    Environment = var.environment
    ManagedBy   = "terraform"
    Workload    = "pixel-streaming"
  }

  selected_azs = slice(data.aws_availability_zones.available.names, 0, length(var.public_subnet_cidrs))
}
