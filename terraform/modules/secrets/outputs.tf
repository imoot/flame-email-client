output "backend_secret_arn" {
  value = aws_secretsmanager_secret.backend.arn
}

output "frontend_secret_arn" {
  value = aws_secretsmanager_secret.frontend.arn
}
