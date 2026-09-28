variable "project_name" {
  description = "Name prefix for CCTV MQTT ingest resources."
  type        = string
  default     = "goteverse-cctv-mqtt"
}

variable "environment" {
  description = "Deployment environment name."
  type        = string
  default     = "poc"
}

variable "aws_region" {
  description = "AWS region."
  type        = string
  default     = "eu-central-1"
}

variable "ingest_token" {
  description = "Shared secret for POST /ingest (Ubuntu forwarder). Leave empty to generate one."
  type        = string
  default     = ""
  sensitive   = true
}

variable "read_token" {
  description = "Shared secret for GET /events. Leave empty to reuse ingest_token."
  type        = string
  default     = ""
  sensitive   = true
}

variable "message_ttl_days" {
  description = "DynamoDB TTL for queryable (sampled) events."
  type        = number
  default     = 90
}

variable "sample_tracker_seconds" {
  description = "Keep at most one dataq/tracker sample per object per this many seconds. 0 stores every tracker row."
  type        = number
  default     = 30
}

variable "archive_raw_batches" {
  description = "If true, write every ingest batch to S3 (expensive). Leave false; sampled Dynamo is the history store."
  type        = bool
  default     = false
}

variable "cors_allow_origins" {
  description = "Browser origins allowed to call GET /events."
  type        = list(string)
  default     = ["*"]
}
