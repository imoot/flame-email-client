variable "domain_name" {
  description = "Root domain managed in Route 53 (e.g. example.com)"
  type        = string
}

variable "app_fqdn" {
  description = "Fully qualified app subdomain (e.g. app.example.com)"
  type        = string
}

variable "app_alb_dns_name" {
  description = "ALB DNS name for the frontend app"
  type        = string
}

variable "app_alb_hosted_zone_id" {
  description = "ALB hosted zone ID for the frontend app"
  type        = string
}
