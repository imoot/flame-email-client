# Backend secret — all API keys as a single JSON blob.
# Each key is extracted individually in the ECS task definition using
# the "secret_arn:KEY_NAME::" syntax (note the double trailing colon).
resource "aws_secretsmanager_secret" "backend" {
  name                    = "${var.app_name}/backend"
  recovery_window_in_days = 7

  tags = { Name = "${var.app_name}-backend-secrets" }
}

resource "aws_secretsmanager_secret_version" "backend" {
  secret_id = aws_secretsmanager_secret.backend.id

  secret_string = jsonencode({
    NYLAS_API_KEY    = var.nylas_api_key
    NYLAS_CLIENT_ID  = var.nylas_client_id
    OPENAI_API_KEY   = var.openai_api_key
    DEEPGRAM_API_KEY = var.deepgram_api_key
    CARTESIA_API_KEY = var.cartesia_api_key
    DAILY_API_KEY    = var.daily_api_key
  })
}

# Frontend secret — runtime env vars only (not baked into the image).
resource "aws_secretsmanager_secret" "frontend" {
  name                    = "${var.app_name}/frontend"
  recovery_window_in_days = 7

  tags = { Name = "${var.app_name}-frontend-secrets" }
}

resource "aws_secretsmanager_secret_version" "frontend" {
  secret_id = aws_secretsmanager_secret.frontend.id

  secret_string = jsonencode({
    BOT_START_URL = var.bot_start_url
  })
}
