# Non-sensitive configuration — safe to commit
aws_region   = "us-east-1"
app_name     = "flame"
environment  = "production"

# Replace with your actual domain managed in Route 53
domain_name   = "example.com"
app_subdomain = "app"

# ECS sizing — adjust based on load testing
backend_cpu    = 1024
backend_memory = 2048
frontend_cpu   = 512
frontend_memory = 1024

backend_desired_count  = 1
frontend_desired_count = 1

llm_model_name     = "gpt-4o-mini"
nylas_redirect_uri = "https://app.example.com/api/auth/callback"
