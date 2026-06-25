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

  primary_worker_region = {
    region           = var.aws_region
    launchTemplateId = aws_launch_template.worker.id
    amiId            = var.worker_ami_id
    instanceType     = var.worker_instance_type
    subnetIds        = length(var.worker_subnet_ids_override) > 0 ? var.worker_subnet_ids_override : aws_subnet.public[*].id
    securityGroupIds = [aws_security_group.worker.id]
  }

  fallback_worker_regions = [
    for worker_region in var.worker_region_fallbacks : {
      region           = worker_region.region
      launchTemplateId = worker_region.launch_template_id
      amiId            = worker_region.ami_id
      instanceType     = coalesce(worker_region.instance_type, var.worker_instance_type)
      subnetIds        = worker_region.subnet_ids
      securityGroupIds = worker_region.security_group_ids
    }
  ]

  worker_regions_json = var.enable_multi_region_workers ? jsonencode(concat([local.primary_worker_region], local.fallback_worker_regions)) : ""
}
