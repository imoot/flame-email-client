locals {
  app_fqdn = "${var.app_subdomain}.${var.domain_name}"
}

module "networking" {
  source     = "./modules/networking"
  app_name   = var.app_name
  aws_region = var.aws_region
}

module "ecr" {
  source   = "./modules/ecr"
  app_name = var.app_name
}

module "secrets" {
  source           = "./modules/secrets"
  app_name         = var.app_name
  nylas_api_key    = var.nylas_api_key
  nylas_client_id  = var.nylas_client_id
  openai_api_key   = var.openai_api_key
  deepgram_api_key = var.deepgram_api_key
  cartesia_api_key = var.cartesia_api_key
  daily_api_key    = var.daily_api_key
  # Use the internal ALB DNS for server-to-server calls — keeps traffic within
  # the VPC and avoids a NAT round-trip.
  bot_start_url = "http://${module.alb.alb_dns_name}/start"
}

module "iam" {
  source              = "./modules/iam"
  app_name            = var.app_name
  backend_secret_arn  = module.secrets.backend_secret_arn
  frontend_secret_arn = module.secrets.frontend_secret_arn
}

module "alb" {
  source            = "./modules/alb"
  app_name          = var.app_name
  vpc_id            = module.networking.vpc_id
  public_subnet_ids = module.networking.public_subnet_ids
  domain_name       = var.domain_name
  app_fqdn          = local.app_fqdn
}

module "ecs" {
  source                 = "./modules/ecs"
  app_name               = var.app_name
  aws_region             = var.aws_region
  vpc_id                 = module.networking.vpc_id
  private_subnet_ids     = module.networking.private_subnet_ids
  alb_sg_id              = module.alb.alb_sg_id
  backend_tg_arn         = module.alb.backend_tg_arn
  frontend_tg_arn        = module.alb.frontend_tg_arn
  execution_role_arn     = module.iam.execution_role_arn
  task_role_arn          = module.iam.task_role_arn
  backend_image_uri      = module.ecr.backend_repo_url
  frontend_image_uri     = module.ecr.frontend_repo_url
  backend_secret_arn     = module.secrets.backend_secret_arn
  frontend_secret_arn    = module.secrets.frontend_secret_arn
  backend_cpu            = var.backend_cpu
  backend_memory         = var.backend_memory
  frontend_cpu           = var.frontend_cpu
  frontend_memory        = var.frontend_memory
  backend_desired_count  = var.backend_desired_count
  frontend_desired_count = var.frontend_desired_count
  llm_model_name         = var.llm_model_name
  nylas_redirect_uri     = var.nylas_redirect_uri
}

# The dns module creates a Route 53 A alias record pointing app_fqdn to the ALB.
module "dns" {
  source      = "./modules/dns"
  domain_name = var.domain_name
  app_fqdn    = local.app_fqdn

  app_alb_dns_name       = module.alb.alb_dns_name
  app_alb_hosted_zone_id = module.alb.alb_hosted_zone_id
}
