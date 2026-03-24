variable "aws_region" {
  description = "AWS region for all resources"
  type        = string
  default     = "us-east-1"
}

variable "app_name" {
  description = "Application name used as a prefix for all resource names"
  type        = string
  default     = "flame"
}

variable "environment" {
  description = "Deployment environment (e.g. production, staging)"
  type        = string
  default     = "production"
}

# ── Domain ────────────────────────────────────────────────────────────────────

variable "domain_name" {
  description = "Root domain name managed in Route 53 (e.g. example.com)"
  type        = string
}

variable "app_subdomain" {
  description = "Subdomain for the frontend app (e.g. 'app' → app.example.com)"
  type        = string
  default     = "app"
}

# ── Secrets (sensitive) ───────────────────────────────────────────────────────
# Pass these via: terraform apply -var-file=secrets.tfvars
# Never commit secrets.tfvars to source control.

variable "nylas_api_key" {
  description = "Nylas API key for email access"
  type        = string
  sensitive   = true
}

variable "nylas_client_id" {
  description = "Nylas client ID for email access"
  type        = string
  sensitive   = true
}

variable "openai_api_key" {
  description = "OpenAI API key (used for LLM, embeddings, and vision)"
  type        = string
  sensitive   = true
}

variable "llm_model_name" {
  description = "OpenAI model name for the main LLM (e.g. gpt-4o-mini)"
  type        = string
  default     = "gpt-4o-mini"
}

variable "nylas_redirect_uri" {
  description = "OAuth redirect URI registered with the Nylas application"
  type        = string
}

variable "deepgram_api_key" {
  description = "Deepgram API key for speech-to-text"
  type        = string
  sensitive   = true
}

variable "cartesia_api_key" {
  description = "Cartesia API key for text-to-speech"
  type        = string
  sensitive   = true
}

variable "daily_api_key" {
  description = "Daily.co API key for WebRTC room creation"
  type        = string
  sensitive   = true
}

# ── ECS sizing ────────────────────────────────────────────────────────────────

variable "backend_cpu" {
  description = "vCPU units for the backend Fargate task (1024 = 1 vCPU)"
  type        = number
  default     = 1024
}

variable "backend_memory" {
  description = "Memory (MiB) for the backend Fargate task"
  type        = number
  default     = 2048
}

variable "frontend_cpu" {
  description = "vCPU units for the frontend Fargate task"
  type        = number
  default     = 512
}

variable "frontend_memory" {
  description = "Memory (MiB) for the frontend Fargate task"
  type        = number
  default     = 1024
}

variable "backend_desired_count" {
  description = "Number of backend ECS tasks. Keep at 1 unless ALB sticky sessions are enabled."
  type        = number
  default     = 1
}

variable "frontend_desired_count" {
  description = "Number of frontend ECS tasks"
  type        = number
  default     = 1
}
