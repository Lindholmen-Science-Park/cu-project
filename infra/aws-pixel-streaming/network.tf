resource "aws_vpc" "main" {
  cidr_block           = var.vpc_cidr
  enable_dns_hostnames = true
  enable_dns_support   = true

  tags = {
    Name = local.name_prefix
  }
}

resource "aws_internet_gateway" "main" {
  vpc_id = aws_vpc.main.id

  tags = {
    Name = local.name_prefix
  }
}

resource "aws_subnet" "public" {
  count = length(var.public_subnet_cidrs)

  vpc_id                  = aws_vpc.main.id
  cidr_block              = var.public_subnet_cidrs[count.index]
  availability_zone       = local.selected_azs[count.index]
  map_public_ip_on_launch = true

  tags = {
    Name = "${local.name_prefix}-public-${count.index + 1}"
  }
}

resource "aws_route_table" "public" {
  vpc_id = aws_vpc.main.id

  route {
    cidr_block = "0.0.0.0/0"
    gateway_id = aws_internet_gateway.main.id
  }

  tags = {
    Name = "${local.name_prefix}-public"
  }
}

resource "aws_route_table_association" "public" {
  count = length(aws_subnet.public)

  subnet_id      = aws_subnet.public[count.index].id
  route_table_id = aws_route_table.public.id
}

resource "aws_security_group" "worker" {
  name        = "${local.name_prefix}-worker"
  description = "GPU pixel streaming worker ingress"
  vpc_id      = aws_vpc.main.id

  dynamic "ingress" {
    for_each = length(var.allowed_ssh_cidrs) > 0 ? [1] : []

    content {
      description = "SSH access for worker debugging"
      from_port   = 22
      to_port     = 22
      protocol    = "tcp"
      cidr_blocks = var.allowed_ssh_cidrs
    }
  }

  dynamic "ingress" {
    for_each = length(var.temporary_ssh_debug_cidrs) > 0 ? [1] : []

    content {
      description = "Temporary SSH debug"
      from_port   = 22
      to_port     = 22
      protocol    = "tcp"
      cidr_blocks = var.temporary_ssh_debug_cidrs
    }
  }

  ingress {
    description = "Omniverse WebRTC signaling"
    from_port   = 49100
    to_port     = 49200
    protocol    = "tcp"
    cidr_blocks = var.allowed_webrtc_cidrs
  }

  ingress {
    description = "Omniverse WebRTC media"
    from_port   = 47998
    to_port     = 47998
    protocol    = "udp"
    cidr_blocks = var.allowed_webrtc_cidrs
  }

  ingress {
    description = "Omniverse WebRTC media TCP fallback"
    from_port   = 47998
    to_port     = 47998
    protocol    = "tcp"
    cidr_blocks = var.allowed_webrtc_cidrs
  }

  ingress {
    description = "Omniverse WebRTC auxiliary UDP ports"
    from_port   = 49100
    to_port     = 49200
    protocol    = "udp"
    cidr_blocks = var.allowed_webrtc_cidrs
  }

  ingress {
    description = "Spectator media fallback"
    from_port   = 48000
    to_port     = 48000
    protocol    = "udp"
    cidr_blocks = var.allowed_webrtc_cidrs
  }

  ingress {
    description = "Speech gateway for CloudFront origin rewrite"
    from_port   = 8088
    to_port     = 8088
    protocol    = "tcp"
    cidr_blocks = var.allowed_webrtc_cidrs
  }

  egress {
    description = "Outbound internet access for bootstrap and AWS APIs"
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = {
    Name = "${local.name_prefix}-worker"
  }
}
