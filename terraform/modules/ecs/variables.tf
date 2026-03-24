variable "app_name" {
  type = string
}

variable "aws_region" {
  type = string
}

variable "vpc_id" {
  type = string
}

variable "private_subnet_ids" {
  type = list(string)
}

variable "alb_sg_id" {
  type = string
}

variable "backend_tg_arn" {
  type = string
}

variable "frontend_tg_arn" {
  type = string
}

variable "execution_role_arn" {
  type = string
}

variable "task_role_arn" {
  type = string
}

variable "backend_image_uri" {
  type = string
}

variable "frontend_image_uri" {
  type = string
}

variable "backend_secret_arn" {
  type = string
}

variable "frontend_secret_arn" {
  type = string
}

variable "backend_cpu" {
  type = number
}

variable "backend_memory" {
  type = number
}

variable "frontend_cpu" {
  type = number
}

variable "frontend_memory" {
  type = number
}

variable "backend_desired_count" {
  type = number
}

variable "frontend_desired_count" {
  type = number
}

variable "llm_model_name" {
  type = string
}

variable "nylas_redirect_uri" {
  type = string
}
