variable "app_name" {
  type = string
}

variable "vpc_id" {
  type = string
}

variable "public_subnet_ids" {
  type = list(string)
}

variable "domain_name" {
  description = "Root domain managed in Route 53 (e.g. example.com)"
  type        = string
}

variable "app_fqdn" {
  description = "Fully qualified app domain (e.g. app.example.com) — used for ACM certificate"
  type        = string
}
