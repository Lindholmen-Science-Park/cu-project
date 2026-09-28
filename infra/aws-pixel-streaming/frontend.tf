resource "aws_s3_bucket" "landing_page" {
  bucket_prefix = local.s3_landing_bucket_prefix

  force_destroy = true

  tags = {
    Name = "${local.name_prefix}-landing-page"
  }
}

resource "aws_s3_bucket_public_access_block" "landing_page" {
  bucket = aws_s3_bucket.landing_page.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_server_side_encryption_configuration" "landing_page" {
  bucket = aws_s3_bucket.landing_page.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_cloudfront_origin_access_control" "landing_page" {
  name                              = "${local.name_prefix}-landing-page"
  description                       = "AccessCity pixel streaming landing page S3 access"
  origin_access_control_origin_type = "s3"
  signing_behavior                  = "always"
  signing_protocol                  = "sigv4"
}

resource "aws_cloudfront_function" "web_twin_spa" {
  name    = "${local.name_prefix}-web-twin-spa"
  runtime = "cloudfront-js-2.0"
  comment = "Rewrite /web-twin and /web-twin/ to the Web Twin SPA index"
  publish = true
  code    = file("${path.module}/cloudfront/web-twin-spa.js")
}

resource "aws_cloudfront_distribution" "landing_page" {
  enabled             = true
  comment             = "${local.name_prefix} landing page"
  default_root_object = "index.html"
  price_class         = "PriceClass_100"
  aliases             = local.landing_page_custom_domain_enabled ? var.landing_page_domain_names : []

  origin {
    domain_name              = aws_s3_bucket.landing_page.bucket_regional_domain_name
    origin_id                = "landing-page-s3"
    origin_access_control_id = aws_cloudfront_origin_access_control.landing_page.id
  }

  default_cache_behavior {
    allowed_methods  = ["GET", "HEAD", "OPTIONS"]
    cached_methods   = ["GET", "HEAD"]
    target_origin_id = "landing-page-s3"

    viewer_protocol_policy = "redirect-to-https"
    compress               = true
    min_ttl                = 0
    default_ttl            = 0
    max_ttl                = 0

    forwarded_values {
      query_string = false

      cookies {
        forward = "none"
      }
    }
  }

  ordered_cache_behavior {
    path_pattern     = "/web-twin*"
    allowed_methods  = ["GET", "HEAD", "OPTIONS"]
    cached_methods   = ["GET", "HEAD"]
    target_origin_id = "landing-page-s3"

    viewer_protocol_policy = "redirect-to-https"
    compress               = true
    min_ttl                = 0
    default_ttl            = 0
    max_ttl                = 0

    forwarded_values {
      query_string = true

      cookies {
        forward = "none"
      }
    }

    function_association {
      event_type   = "viewer-request"
      function_arn = aws_cloudfront_function.web_twin_spa.arn
    }
  }

  restrictions {
    geo_restriction {
      restriction_type = "none"
    }
  }

  viewer_certificate {
    cloudfront_default_certificate = !local.landing_page_custom_domain_enabled
    acm_certificate_arn            = local.landing_page_custom_domain_enabled ? local.landing_page_certificate_arn : null
    ssl_support_method             = local.landing_page_custom_domain_enabled ? "sni-only" : null
    minimum_protocol_version       = local.landing_page_custom_domain_enabled ? "TLSv1.2_2021" : null
  }

  tags = {
    Name = "${local.name_prefix}-landing-page"
  }
}

data "aws_iam_policy_document" "landing_page_bucket" {
  statement {
    actions   = ["s3:GetObject"]
    resources = ["${aws_s3_bucket.landing_page.arn}/*"]

    principals {
      type        = "Service"
      identifiers = ["cloudfront.amazonaws.com"]
    }

    condition {
      test     = "StringEquals"
      variable = "AWS:SourceArn"
      values   = [aws_cloudfront_distribution.landing_page.arn]
    }
  }
}

resource "aws_s3_bucket_policy" "landing_page" {
  bucket = aws_s3_bucket.landing_page.id
  policy = data.aws_iam_policy_document.landing_page_bucket.json
}

resource "aws_s3_object" "landing_page_index" {
  bucket       = aws_s3_bucket.landing_page.id
  key          = "index.html"
  source       = "${path.module}/../../landing-page/index.html"
  content_type = "text/html; charset=utf-8"
  etag         = filemd5("${path.module}/../../landing-page/index.html")
}

resource "aws_s3_object" "landing_page_styles" {
  bucket       = aws_s3_bucket.landing_page.id
  key          = "styles.css"
  source       = "${path.module}/../../landing-page/styles.css"
  content_type = "text/css; charset=utf-8"
  etag         = filemd5("${path.module}/../../landing-page/styles.css")
}

resource "aws_s3_object" "landing_page_app" {
  bucket       = aws_s3_bucket.landing_page.id
  key          = "app.js"
  source       = "${path.module}/../../landing-page/app.js"
  content_type = "text/javascript; charset=utf-8"
  etag         = filemd5("${path.module}/../../landing-page/app.js")
}

resource "aws_s3_object" "landing_page_config" {
  bucket       = aws_s3_bucket.landing_page.id
  key          = "config.js"
  content_type = "text/javascript; charset=utf-8"
  content = templatefile("${path.module}/../../landing-page/config.js.tftpl", {
    broker_api_endpoint = aws_apigatewayv2_api.broker.api_endpoint
    viewer_url          = local.viewer_public_url
  })
  etag = md5(templatefile("${path.module}/../../landing-page/config.js.tftpl", {
    broker_api_endpoint = aws_apigatewayv2_api.broker.api_endpoint
    viewer_url          = local.viewer_public_url
  }))
}

locals {
  landing_page_assets = {
    "assets/background.svg" = {
      source       = "${path.module}/../../landing-page/assets/background.svg"
      content_type = "image/svg+xml"
    }
    "assets/logo-animation.gif" = {
      source       = "${path.module}/../../landing-page/assets/logo-animation.gif"
      content_type = "image/gif"
    }
    "assets/logo-mark.svg" = {
      source       = "${path.module}/../../landing-page/assets/logo-mark.svg"
      content_type = "image/svg+xml"
    }
    "assets/logo-wordmark.svg" = {
      source       = "${path.module}/../../landing-page/assets/logo-wordmark.svg"
      content_type = "image/svg+xml"
    }
    "assets/citiverses-lockup.svg" = {
      source       = "${path.module}/../../landing-page/assets/citiverses-lockup.svg"
      content_type = "image/svg+xml"
    }
    "assets/eu-cofunded.svg" = {
      source       = "${path.module}/../../landing-page/assets/eu-cofunded.svg"
      content_type = "image/svg+xml"
    }
  }
}

resource "aws_s3_object" "landing_page_assets" {
  for_each = local.landing_page_assets

  bucket       = aws_s3_bucket.landing_page.id
  key          = each.key
  source       = each.value.source
  content_type = each.value.content_type
  etag         = filemd5(each.value.source)
}

locals {
  web_twin_dist_dir   = "${path.module}/../../web-twin/dist"
  web_twin_dist_files = try(fileset(local.web_twin_dist_dir, "**/*"), toset([]))
}

resource "aws_s3_object" "web_twin" {
  for_each = local.web_twin_dist_files

  bucket = aws_s3_bucket.landing_page.id
  key    = "web-twin/${each.value}"
  source = "${local.web_twin_dist_dir}/${each.value}"
  etag   = filemd5("${local.web_twin_dist_dir}/${each.value}")
  content_type = lookup({
    css   = "text/css; charset=utf-8"
    gif   = "image/gif"
    html  = "text/html; charset=utf-8"
    jpeg  = "image/jpeg"
    jpg   = "image/jpeg"
    js    = "text/javascript; charset=utf-8"
    json  = "application/json"
    map   = "application/json"
    png   = "image/png"
    svg   = "image/svg+xml"
    wasm  = "application/wasm"
    webp  = "image/webp"
    woff  = "font/woff"
    woff2 = "font/woff2"
  }, lower(regex("[^.]+$", each.value)), "application/octet-stream")
}

resource "aws_s3_bucket" "viewer" {
  bucket_prefix = local.s3_viewer_bucket_prefix

  force_destroy = true

  tags = {
    Name = "${local.name_prefix}-viewer"
  }
}

resource "aws_s3_bucket_public_access_block" "viewer" {
  bucket = aws_s3_bucket.viewer.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_server_side_encryption_configuration" "viewer" {
  bucket = aws_s3_bucket.viewer.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_cloudfront_origin_access_control" "viewer" {
  name                              = "${local.name_prefix}-viewer"
  description                       = "AccessCity pixel streaming viewer S3 access"
  origin_access_control_origin_type = "s3"
  signing_behavior                  = "always"
  signing_protocol                  = "sigv4"
}

resource "aws_cloudfront_distribution" "viewer" {
  enabled             = true
  comment             = "${local.name_prefix} stream viewer"
  default_root_object = "index.html"
  price_class         = "PriceClass_100"
  aliases             = local.viewer_custom_domain_enabled ? var.viewer_domain_names : []

  origin {
    domain_name              = aws_s3_bucket.viewer.bucket_regional_domain_name
    origin_id                = "viewer-s3"
    origin_access_control_id = aws_cloudfront_origin_access_control.viewer.id
  }

  origin {
    domain_name = "example.com"
    origin_id   = "signaling-placeholder"

    custom_origin_config {
      http_port                = 80
      https_port               = 443
      origin_protocol_policy   = "http-only"
      origin_ssl_protocols     = ["TLSv1.2"]
      origin_read_timeout      = 60
      origin_keepalive_timeout = 5
    }
  }

  default_cache_behavior {
    allowed_methods  = ["GET", "HEAD", "OPTIONS"]
    cached_methods   = ["GET", "HEAD"]
    target_origin_id = "viewer-s3"

    viewer_protocol_policy = "allow-all"
    compress               = true
    min_ttl                = 0
    default_ttl            = 0
    max_ttl                = 0

    forwarded_values {
      query_string = true

      cookies {
        forward = "none"
      }
    }
  }

  ordered_cache_behavior {
    path_pattern     = "/signaling*"
    allowed_methods  = ["GET", "HEAD", "OPTIONS"]
    cached_methods   = ["GET", "HEAD"]
    target_origin_id = "signaling-placeholder"

    viewer_protocol_policy = "https-only"
    compress               = false
    min_ttl                = 0
    default_ttl            = 0
    max_ttl                = 0

    forwarded_values {
      query_string = true
      headers      = ["*"]

      cookies {
        forward = "none"
      }
    }

    lambda_function_association {
      event_type   = "origin-request"
      lambda_arn   = aws_lambda_function.signaling_edge.qualified_arn
      include_body = false
    }
  }

  ordered_cache_behavior {
    path_pattern     = "/speech/v1*"
    allowed_methods  = ["DELETE", "GET", "HEAD", "OPTIONS", "PATCH", "POST", "PUT"]
    cached_methods   = ["GET", "HEAD"]
    target_origin_id = "signaling-placeholder"

    viewer_protocol_policy = "https-only"
    compress               = false
    min_ttl                = 0
    default_ttl            = 0
    max_ttl                = 0

    forwarded_values {
      query_string = true
      headers      = ["*"]

      cookies {
        forward = "none"
      }
    }

    lambda_function_association {
      event_type   = "origin-request"
      lambda_arn   = aws_lambda_function.signaling_edge.qualified_arn
      include_body = false
    }
  }

  custom_error_response {
    error_code         = 403
    response_code      = 200
    response_page_path = "/index.html"
  }

  restrictions {
    geo_restriction {
      restriction_type = "none"
    }
  }

  viewer_certificate {
    cloudfront_default_certificate = !local.viewer_custom_domain_enabled
    acm_certificate_arn            = local.viewer_custom_domain_enabled ? local.viewer_certificate_arn : null
    ssl_support_method             = local.viewer_custom_domain_enabled ? "sni-only" : null
    minimum_protocol_version       = local.viewer_custom_domain_enabled ? "TLSv1.2_2021" : null
  }

  tags = {
    Name = "${local.name_prefix}-viewer"
  }
}

data "aws_iam_policy_document" "viewer_bucket" {
  statement {
    actions   = ["s3:GetObject"]
    resources = ["${aws_s3_bucket.viewer.arn}/*"]

    principals {
      type        = "Service"
      identifiers = ["cloudfront.amazonaws.com"]
    }

    condition {
      test     = "StringEquals"
      variable = "AWS:SourceArn"
      values   = [aws_cloudfront_distribution.viewer.arn]
    }
  }
}

resource "aws_s3_bucket_policy" "viewer" {
  bucket = aws_s3_bucket.viewer.id
  policy = data.aws_iam_policy_document.viewer_bucket.json
}

locals {
  viewer_dist_dir   = "${path.module}/../../web-viewer-sample-main/dist"
  viewer_dist_files = fileset(local.viewer_dist_dir, "**/*")
}

resource "aws_s3_object" "viewer" {
  for_each = local.viewer_dist_files

  bucket = aws_s3_bucket.viewer.id
  key    = each.value
  source = "${local.viewer_dist_dir}/${each.value}"
  etag   = filemd5("${local.viewer_dist_dir}/${each.value}")
  content_type = lookup({
    css   = "text/css; charset=utf-8"
    gif   = "image/gif"
    html  = "text/html; charset=utf-8"
    jpeg  = "image/jpeg"
    jpg   = "image/jpeg"
    js    = "text/javascript; charset=utf-8"
    json  = "application/json"
    mp3   = "audio/mpeg"
    mp4   = "video/mp4"
    png   = "image/png"
    svg   = "image/svg+xml"
    wasm  = "application/wasm"
    wav   = "audio/wav"
    webp  = "image/webp"
    woff  = "font/woff"
    woff2 = "font/woff2"
  }, lower(regex("[^.]+$", each.value)), "application/octet-stream")
}
