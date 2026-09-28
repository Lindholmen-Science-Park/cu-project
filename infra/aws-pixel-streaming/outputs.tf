output "api_endpoint" {
  description = "Broker API endpoint."
  value       = aws_apigatewayv2_api.broker.api_endpoint
}

output "artifact_bucket_name" {
  description = "S3 bucket for worker config and application artifacts."
  value       = aws_s3_bucket.artifacts.bucket
}

output "landing_page_url" {
  description = "CloudFront URL for the standalone pixel streaming landing page."
  value       = local.landing_page_public_url
}

output "web_twin_url" {
  description = "CloudFront URL for AccessCity Web Twin on the landing-page distribution (/web-twin)."
  value       = "${local.landing_page_public_url}/web-twin/"
}

output "viewer_url" {
  description = "CloudFront URL for the hosted Omniverse WebRTC viewer."
  value       = local.viewer_public_url
}

output "landing_page_acm_certificate_arn" {
  description = "Requested us-east-1 ACM certificate ARN for the landing page, if Terraform created one."
  value       = local.landing_page_requested_certificate_arn
}

output "landing_page_acm_validation_records" {
  description = "DNS CNAME records Peter must add before the landing page certificate can be attached to CloudFront."
  value = var.create_landing_page_acm_certificate && length(var.landing_page_domain_names) > 0 ? [
    for option in aws_acm_certificate.landing_page[0].domain_validation_options : {
      domain_name = option.domain_name
      name        = option.resource_record_name
      type        = option.resource_record_type
      value       = option.resource_record_value
    }
  ] : []
}

output "landing_page_dns_target" {
  description = "Final DNS target for Peter after the certificate is issued and the custom domain is attached."
  value = {
    names                  = var.landing_page_domain_names
    cloudfront_domain_name = aws_cloudfront_distribution.landing_page.domain_name
    cloudfront_zone_id     = aws_cloudfront_distribution.landing_page.hosted_zone_id
    subdomain_record_type  = "CNAME"
    apex_record_type       = "ALIAS/ANAME or Route53 A/AAAA alias"
  }
}

output "viewer_acm_certificate_arn" {
  description = "Requested us-east-1 ACM certificate ARN for the viewer, if Terraform created one."
  value       = local.viewer_requested_certificate_arn
}

output "viewer_acm_validation_records" {
  description = "DNS CNAME records Peter must add before the viewer certificate can be attached to CloudFront."
  value = var.create_viewer_acm_certificate && length(var.viewer_domain_names) > 0 ? [
    for option in aws_acm_certificate.viewer[0].domain_validation_options : {
      domain_name = option.domain_name
      name        = option.resource_record_name
      type        = option.resource_record_type
      value       = option.resource_record_value
    }
  ] : []
}

output "landing_page_distribution_id" {
  description = "CloudFront distribution ID for landing page cache invalidations."
  value       = aws_cloudfront_distribution.landing_page.id
}

output "viewer_distribution_id" {
  description = "CloudFront distribution ID for stream viewer cache invalidations."
  value       = aws_cloudfront_distribution.viewer.id
}

output "landing_page_bucket_name" {
  description = "Private S3 bucket that stores the standalone landing page."
  value       = aws_s3_bucket.landing_page.bucket
}

output "session_table_name" {
  description = "DynamoDB table storing session and worker state."
  value       = aws_dynamodb_table.sessions.name
}

output "share_table_name" {
  description = "DynamoDB table storing anonymous expiring share snapshots."
  value       = aws_dynamodb_table.shares.name
}

output "worker_launch_template_id" {
  description = "Launch template used by the broker when starting GPU workers."
  value       = aws_launch_template.worker.id
}

output "worker_security_group_id" {
  description = "Security group attached to GPU workers."
  value       = aws_security_group.worker.id
}

output "public_subnet_ids" {
  description = "Public subnet IDs used for GPU workers."
  value       = aws_subnet.public[*].id
}

output "worker_log_group_name" {
  description = "CloudWatch log group reserved for worker logs."
  value       = aws_cloudwatch_log_group.worker.name
}
