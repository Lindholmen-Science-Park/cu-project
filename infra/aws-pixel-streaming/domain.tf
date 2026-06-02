locals {
  landing_page_requested_certificate_arn = (
    var.create_landing_page_acm_certificate && length(var.landing_page_domain_names) > 0
    ? aws_acm_certificate.landing_page[0].arn
    : ""
  )
  landing_page_certificate_arn = var.landing_page_acm_certificate_arn != "" ? var.landing_page_acm_certificate_arn : local.landing_page_requested_certificate_arn
  landing_page_custom_domain_enabled = (
    var.attach_landing_page_custom_domain
    && length(var.landing_page_domain_names) > 0
    && local.landing_page_certificate_arn != ""
  )

  viewer_requested_certificate_arn = (
    var.create_viewer_acm_certificate && length(var.viewer_domain_names) > 0
    ? aws_acm_certificate.viewer[0].arn
    : ""
  )
  viewer_certificate_arn = var.viewer_acm_certificate_arn != "" ? var.viewer_acm_certificate_arn : local.viewer_requested_certificate_arn
  viewer_custom_domain_enabled = (
    var.attach_viewer_custom_domain
    && length(var.viewer_domain_names) > 0
    && local.viewer_certificate_arn != ""
  )

  landing_page_public_url = local.landing_page_custom_domain_enabled ? "https://${var.landing_page_domain_names[0]}" : "https://${aws_cloudfront_distribution.landing_page.domain_name}"
  viewer_public_url       = local.viewer_custom_domain_enabled ? "https://${var.viewer_domain_names[0]}" : "https://${aws_cloudfront_distribution.viewer.domain_name}"
}

resource "aws_acm_certificate" "landing_page" {
  count = var.create_landing_page_acm_certificate && length(var.landing_page_domain_names) > 0 ? 1 : 0

  provider = aws.us_east_1

  domain_name               = var.landing_page_domain_names[0]
  subject_alternative_names = slice(var.landing_page_domain_names, 1, length(var.landing_page_domain_names))
  validation_method         = "DNS"

  lifecycle {
    create_before_destroy = true
  }

  tags = {
    Name = "${local.name_prefix}-landing-page"
  }
}

resource "aws_acm_certificate" "viewer" {
  count = var.create_viewer_acm_certificate && length(var.viewer_domain_names) > 0 ? 1 : 0

  provider = aws.us_east_1

  domain_name               = var.viewer_domain_names[0]
  subject_alternative_names = slice(var.viewer_domain_names, 1, length(var.viewer_domain_names))
  validation_method         = "DNS"

  lifecycle {
    create_before_destroy = true
  }

  tags = {
    Name = "${local.name_prefix}-viewer"
  }
}
