variable "project_name" {
  description = "Name prefix used for AWS resources."
  type        = string
  default     = "goteverse-pixel-streaming"
}

variable "environment" {
  description = "Deployment environment name."
  type        = string
  default     = "poc"
}

variable "aws_region" {
  description = "AWS region for the PoC environment."
  type        = string
  default     = "eu-central-1"
}

variable "vpc_cidr" {
  description = "CIDR block for the PoC VPC."
  type        = string
  default     = "10.42.0.0/16"
}

variable "public_subnet_cidrs" {
  description = "CIDR blocks for public worker subnets."
  type        = list(string)
  default     = ["10.42.10.0/24", "10.42.20.0/24"]
}

variable "worker_subnet_ids_override" {
  description = "Optional existing subnet IDs to use for GPU worker launches. Leave empty to use Terraform-created public subnets."
  type        = list(string)
  default     = []
}

variable "allowed_webrtc_cidrs" {
  description = "CIDR ranges allowed to reach worker signaling and media ports."
  type        = list(string)
  default     = ["0.0.0.0/0"]
}

variable "allowed_ssh_cidrs" {
  description = "CIDR ranges allowed to SSH into GPU workers for operational debugging."
  type        = list(string)
  default     = []
}

variable "temporary_ssh_debug_cidrs" {
  description = "Additional live SSH debug CIDRs kept separate to avoid removing manually-added access during maintenance."
  type        = list(string)
  default     = []
}

variable "worker_ami_id" {
  description = "Custom GPU worker AMI ID. Leave empty until the AMI has been built."
  type        = string
  default     = ""
}

variable "worker_instance_type" {
  description = "GPU worker EC2 instance type."
  type        = string
  default     = "g6e.xlarge"
}

variable "worker_key_name" {
  description = "Optional EC2 key pair name for SSH access to PoC GPU workers."
  type        = string
  default     = ""
}

variable "enable_multi_region_workers" {
  description = "Enable ordered fallback worker launches across the primary region and worker_region_fallbacks."
  type        = bool
  default     = false
}

variable "worker_region_fallbacks" {
  description = "Fallback worker regions in launch priority order. Each region needs a copied worker AMI, launch template, subnets, and worker security group in that region."
  type = list(object({
    region             = string
    launch_template_id = string
    ami_id             = string
    instance_type      = optional(string)
    subnet_ids         = list(string)
    security_group_ids = list(string)
  }))
  default = []
}

variable "max_concurrent_sessions" {
  description = "Maximum number of simultaneous streaming sessions allowed by the broker."
  type        = number
  default     = 1
}

variable "landing_page_domain_names" {
  description = "Custom hostnames for the landing page CloudFront distribution, for example accesscity.io and www.accesscity.io."
  type        = list(string)
  default     = []
}

variable "create_landing_page_acm_certificate" {
  description = "Request a DNS-validated ACM certificate in us-east-1 for landing_page_domain_names."
  type        = bool
  default     = false
}

variable "landing_page_acm_certificate_arn" {
  description = "Issued us-east-1 ACM certificate ARN to attach to the landing page CloudFront distribution."
  type        = string
  default     = ""
}

variable "attach_landing_page_custom_domain" {
  description = "Attach landing_page_domain_names to CloudFront. Enable only after the ACM certificate is issued."
  type        = bool
  default     = false
}

variable "viewer_domain_names" {
  description = "Optional custom hostnames for the hosted WebRTC viewer CloudFront distribution."
  type        = list(string)
  default     = []
}

variable "create_viewer_acm_certificate" {
  description = "Request a DNS-validated ACM certificate in us-east-1 for viewer_domain_names."
  type        = bool
  default     = false
}

variable "viewer_acm_certificate_arn" {
  description = "Issued us-east-1 ACM certificate ARN to attach to the viewer CloudFront distribution."
  type        = string
  default     = ""
}

variable "attach_viewer_custom_domain" {
  description = "Attach viewer_domain_names to CloudFront. Enable only after the ACM certificate is issued."
  type        = bool
  default     = false
}

variable "worker_root_volume_size_gb" {
  description = "Root EBS volume size for GPU workers."
  type        = number
  default     = 256
}

variable "worker_idle_timeout_minutes" {
  description = "Minutes before idle workers are terminated by cleanup."
  type        = number
  default     = 10
}

variable "worker_claim_timeout_minutes" {
  description = "Minutes before a reserved warm worker with no viewer connection is released back to the pool."
  type        = number
  default     = 3
}

variable "stale_session_timeout_minutes" {
  description = "Minutes before starting sessions without a ready worker are considered stale."
  type        = number
  default     = 30
}

variable "worker_max_lifetime_minutes" {
  description = "Hard wall-clock lifetime for a GPU worker from EC2 LaunchTime, even if DynamoDB still has a live session. Prevents forgotten g6e instances from running for days."
  type        = number
  default     = 480
}

variable "worker_orphan_grace_seconds" {
  description = "Seconds a newly launched tagged worker may exist before cleanup requires a live DynamoDB session. Covers the RunInstances-to-PutItem race."
  type        = number
  default     = 180
}

variable "worker_sweep_regions" {
  description = "Extra AWS regions scanned for tagged GPU workers. Always includes aws_region and configured worker fallbacks. Keep historical regions here after a region move."
  type        = list(string)
  default     = ["eu-central-1", "eu-north-1"]
}

variable "cleanup_schedule_expression" {
  description = "EventBridge schedule for GPU worker cleanup and orphan sweep."
  type        = string
  default     = "rate(1 minute)"
}

variable "warm_pool_enabled" {
  description = "Keep pre-warmed GPU workers available during the configured local-hours schedule."
  type        = bool
  default     = false
}

variable "warm_pool_target_ready" {
  description = "Number of ready spare workers to keep available while the warm pool schedule is active."
  type        = number
  default     = 1
}

variable "warm_pool_start_hour" {
  description = "Local hour when scheduled warm capacity starts, inclusive."
  type        = number
  default     = 8
}

variable "warm_pool_end_hour" {
  description = "Local hour when scheduled warm capacity ends, exclusive."
  type        = number
  default     = 18
}

variable "warm_pool_timezone" {
  description = "IANA timezone used for the warm pool schedule."
  type        = string
  default     = "Europe/Stockholm"
}

variable "ai_agent_api_url" {
  description = "City AI agent chat URL used by the anonymous WordPress/CU POST /chat proxy. Credentials stay in Lambda env, never in the browser."
  type        = string
  default     = "https://accesscity.goteborg.se/api/chat"
}

variable "ai_agent_username" {
  description = "Optional HTTP Basic Auth username for the city AI agent. Leave empty when the upstream needs no auth."
  type        = string
  default     = ""
  sensitive   = true
}

variable "ai_agent_password" {
  description = "Optional HTTP Basic Auth password for the city AI agent. Leave empty when the upstream needs no auth."
  type        = string
  default     = ""
  sensitive   = true
}

variable "ai_agent_timeout" {
  description = "Upstream AI agent timeout in seconds. Keep under API Gateway's 30s HTTP API limit."
  type        = number
  default     = 28
}

variable "monthly_budget_limit_usd" {
  description = "Monthly cost budget limit in USD for this PoC."
  type        = string
  default     = "500"
}

variable "budget_alert_emails" {
  description = "Email addresses that receive AWS Budgets alerts."
  type        = list(string)
  default     = []
}
