# ── CloudWatch Log Groups ─────────────────────────────────────────────────────

resource "aws_cloudwatch_log_group" "backend" {
  name              = "/ecs/${var.app_name}/backend"
  retention_in_days = 30
}

resource "aws_cloudwatch_log_group" "frontend" {
  name              = "/ecs/${var.app_name}/frontend"
  retention_in_days = 30
}

# ── ECS Cluster ───────────────────────────────────────────────────────────────

resource "aws_ecs_cluster" "main" {
  name = var.app_name

  setting {
    name  = "containerInsights"
    value = "enabled"
  }
}

resource "aws_ecs_cluster_capacity_providers" "main" {
  cluster_name       = aws_ecs_cluster.main.name
  capacity_providers = ["FARGATE", "FARGATE_SPOT"]
}

# ── Task Definitions ──────────────────────────────────────────────────────────

resource "aws_ecs_task_definition" "backend" {
  family                   = "${var.app_name}-backend"
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = var.backend_cpu
  memory                   = var.backend_memory
  execution_role_arn       = var.execution_role_arn
  task_role_arn            = var.task_role_arn

  container_definitions = jsonencode([{
    name      = "backend"
    image     = "${var.backend_image_uri}:latest"
    essential = true

    portMappings = [{
      containerPort = 8000
      protocol      = "tcp"
    }]

    # Non-sensitive runtime config — safe to put in plain environment
    environment = [
      # Bot tool self-calls stay in-process; loopback avoids the ALB round-trip.
      { name = "DAILY_API_URL",      value = "https://api.daily.co/v1" },
      { name = "LLM_MODEL_NAME",     value = var.llm_model_name },
      { name = "NYLAS_REDIRECT_URI", value = var.nylas_redirect_uri },
    ]

    # Sensitive values injected from Secrets Manager at container start.
    # Syntax: "secret_arn:KEY_NAME::" — note the double trailing colon.
    secrets = [
      { name = "NYLAS_API_KEY",    valueFrom = "${var.backend_secret_arn}:NYLAS_API_KEY::" },
      { name = "NYLAS_CLIENT_ID",  valueFrom = "${var.backend_secret_arn}:NYLAS_CLIENT_ID::" },
      { name = "OPENAI_API_KEY",   valueFrom = "${var.backend_secret_arn}:OPENAI_API_KEY::" },
      { name = "DEEPGRAM_API_KEY", valueFrom = "${var.backend_secret_arn}:DEEPGRAM_API_KEY::" },
      { name = "CARTESIA_API_KEY", valueFrom = "${var.backend_secret_arn}:CARTESIA_API_KEY::" },
      { name = "DAILY_API_KEY",    valueFrom = "${var.backend_secret_arn}:DAILY_API_KEY::" },
    ]

    logConfiguration = {
      logDriver = "awslogs"
      options = {
        "awslogs-group"         = aws_cloudwatch_log_group.backend.name
        "awslogs-region"        = var.aws_region
        "awslogs-stream-prefix" = "ecs"
      }
    }
  }])
}

resource "aws_ecs_task_definition" "frontend" {
  family                   = "${var.app_name}-frontend"
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = var.frontend_cpu
  memory                   = var.frontend_memory
  execution_role_arn       = var.execution_role_arn
  task_role_arn            = var.task_role_arn

  container_definitions = jsonencode([{
    name      = "frontend"
    image     = "${var.frontend_image_uri}:latest"
    essential = true

    portMappings = [{
      containerPort = 3000
      protocol      = "tcp"
    }]

    # BOT_START_URL is a server-side runtime env var injected at container start.
    secrets = [
      { name = "BOT_START_URL", valueFrom = "${var.frontend_secret_arn}:BOT_START_URL::" },
    ]

    logConfiguration = {
      logDriver = "awslogs"
      options = {
        "awslogs-group"         = aws_cloudwatch_log_group.frontend.name
        "awslogs-region"        = var.aws_region
        "awslogs-stream-prefix" = "ecs"
      }
    }
  }])
}

# ── Security Groups ───────────────────────────────────────────────────────────

resource "aws_security_group" "backend_tasks" {
  name   = "${var.app_name}-backend-tasks"
  vpc_id = var.vpc_id

  ingress {
    description     = "From ALB only"
    from_port       = 8000
    to_port         = 8000
    protocol        = "tcp"
    security_groups = [var.alb_sg_id]
  }

  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = { Name = "${var.app_name}-backend-tasks-sg" }
}

resource "aws_security_group" "frontend_tasks" {
  name   = "${var.app_name}-frontend-tasks"
  vpc_id = var.vpc_id

  ingress {
    description     = "From ALB only"
    from_port       = 3000
    to_port         = 3000
    protocol        = "tcp"
    security_groups = [var.alb_sg_id]
  }

  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = { Name = "${var.app_name}-frontend-tasks-sg" }
}

# ── ECS Services ──────────────────────────────────────────────────────────────

resource "aws_ecs_service" "backend" {
  name            = "${var.app_name}-backend"
  cluster         = aws_ecs_cluster.main.id
  task_definition = aws_ecs_task_definition.backend.arn
  desired_count   = var.backend_desired_count
  launch_type     = "FARGATE"

  # SCALING WARNING: desired_count > 1 requires ALB sticky sessions.
  # Each ECS task holds in-memory asyncio.Event objects for the RTVI confirm
  # flow (bot_tools.py _pending_confirmations dict). If a confirm_result message
  # routes to a different task than the one that started the bot session, the
  # event will never fire. Enable ALB stickiness (cookie-based) before scaling.

  network_configuration {
    subnets          = var.private_subnet_ids
    security_groups  = [aws_security_group.backend_tasks.id]
    assign_public_ip = false
  }

  load_balancer {
    target_group_arn = var.backend_tg_arn
    container_name   = "backend"
    container_port   = 8000
  }

  deployment_minimum_healthy_percent = 100
  deployment_maximum_percent         = 200

  # Allow CI/CD to update the task definition revision without Terraform drift.
  lifecycle {
    ignore_changes = [task_definition]
  }

  depends_on = [var.backend_tg_arn]
}

resource "aws_ecs_service" "frontend" {
  name            = "${var.app_name}-frontend"
  cluster         = aws_ecs_cluster.main.id
  task_definition = aws_ecs_task_definition.frontend.arn
  desired_count   = var.frontend_desired_count
  launch_type     = "FARGATE"

  network_configuration {
    subnets          = var.private_subnet_ids
    security_groups  = [aws_security_group.frontend_tasks.id]
    assign_public_ip = false
  }

  load_balancer {
    target_group_arn = var.frontend_tg_arn
    container_name   = "frontend"
    container_port   = 3000
  }

  deployment_minimum_healthy_percent = 100
  deployment_maximum_percent         = 200

  lifecycle {
    ignore_changes = [task_definition]
  }

  depends_on = [var.frontend_tg_arn]
}
