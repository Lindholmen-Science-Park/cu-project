data "archive_file" "signaling_edge_lambda" {
  type = "zip"
  source {
    content = templatefile("${path.module}/lambda/signaling-edge/app.js.tftpl", {
      broker_api_endpoint = aws_apigatewayv2_api.broker.api_endpoint
    })
    filename = "app.js"
  }
  output_path = "${path.module}/signaling-edge.zip"
}

data "aws_iam_policy_document" "edge_lambda_assume_role" {
  statement {
    actions = ["sts:AssumeRole"]

    principals {
      type = "Service"
      identifiers = [
        "lambda.amazonaws.com",
        "edgelambda.amazonaws.com",
      ]
    }
  }
}

resource "aws_iam_role" "signaling_edge_lambda" {
  name               = "${local.name_prefix}-signaling-edge-lambda"
  assume_role_policy = data.aws_iam_policy_document.edge_lambda_assume_role.json
}

data "aws_iam_policy_document" "signaling_edge_lambda" {
  statement {
    actions = [
      "logs:CreateLogGroup",
      "logs:CreateLogStream",
      "logs:PutLogEvents",
    ]
    resources = ["*"]
  }
}

resource "aws_iam_role_policy" "signaling_edge_lambda" {
  name   = "${local.name_prefix}-signaling-edge-lambda"
  role   = aws_iam_role.signaling_edge_lambda.id
  policy = data.aws_iam_policy_document.signaling_edge_lambda.json
}

resource "aws_lambda_function" "signaling_edge" {
  provider = aws.us_east_1

  function_name    = "${local.name_prefix}-signaling-edge"
  role             = aws_iam_role.signaling_edge_lambda.arn
  handler          = "app.handler"
  runtime          = "nodejs20.x"
  filename         = data.archive_file.signaling_edge_lambda.output_path
  source_code_hash = data.archive_file.signaling_edge_lambda.output_base64sha256
  publish          = true

  depends_on = [
    aws_iam_role_policy.signaling_edge_lambda,
  ]
}
