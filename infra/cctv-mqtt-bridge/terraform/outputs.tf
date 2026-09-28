output "api_endpoint" {
  description = "HTTPS base URL for ingest and event queries."
  value       = aws_apigatewayv2_api.cctv.api_endpoint
}

output "ingest_url" {
  description = "POST this URL from the Ubuntu forwarder."
  value       = "${aws_apigatewayv2_api.cctv.api_endpoint}/ingest"
}

output "events_url" {
  description = "GET recent MQTT events."
  value       = "${aws_apigatewayv2_api.cctv.api_endpoint}/events"
}

output "calendar_url" {
  description = "GET the normalized Frölunda home-game calendar."
  value       = "${aws_apigatewayv2_api.cctv.api_endpoint}/calendar"
}

output "forecast_url" {
  description = "GET the separate match-day forecast contract."
  value       = "${aws_apigatewayv2_api.cctv.api_endpoint}/venue/forecast"
}

output "archive_bucket" {
  description = "S3 bucket for raw ingest batches."
  value       = aws_s3_bucket.archive.bucket
}

output "ingest_token" {
  description = "Put this in ansible/secrets.yml as ingest_token."
  value       = local.ingest_token
  sensitive   = true
}

output "read_token" {
  description = "Authorization bearer for GET /events."
  value       = local.read_token
  sensitive   = true
}
