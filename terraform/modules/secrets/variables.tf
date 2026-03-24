variable "app_name" {
  type = string
}

variable "nylas_api_key" {
  type      = string
  sensitive = true
}

variable "nylas_client_id" {
  type      = string
  sensitive = true
}

variable "openai_api_key" {
  type      = string
  sensitive = true
}

variable "deepgram_api_key" {
  type      = string
  sensitive = true
}

variable "cartesia_api_key" {
  type      = string
  sensitive = true
}

variable "daily_api_key" {
  type      = string
  sensitive = true
}

variable "bot_start_url" {
  description = "URL the Next.js server uses to start a bot session (e.g. http://<alb_dns>/start)"
  type        = string
}
