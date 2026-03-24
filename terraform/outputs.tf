output "app_url" {
  description = "Public app URL"
  value       = "https://${var.app_subdomain}.${var.domain_name}"
}

output "alb_dns_name" {
  description = "ALB DNS name (use for internal BOT_START_URL if not using custom domain)"
  value       = module.alb.alb_dns_name
}

output "ecr_backend_url" {
  description = "ECR repository URL for the backend image"
  value       = module.ecr.backend_repo_url
}

output "ecr_frontend_url" {
  description = "ECR repository URL for the frontend image"
  value       = module.ecr.frontend_repo_url
}

output "ecs_cluster_name" {
  description = "ECS cluster name (for aws ecs update-service commands)"
  value       = module.ecs.cluster_name
}

output "backend_service_name" {
  description = "ECS backend service name"
  value       = module.ecs.backend_service_name
}

output "frontend_service_name" {
  description = "ECS frontend service name"
  value       = module.ecs.frontend_service_name
}

output "vpc_id" {
  description = "VPC ID"
  value       = module.networking.vpc_id
}
