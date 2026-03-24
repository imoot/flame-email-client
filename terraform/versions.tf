terraform {
  required_version = ">= 1.6"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.50"
    }
  }

  # Configure backend with -backend-config flags or a backend.hcl file:
  #   terraform init -backend-config=backend.hcl
  # Example backend.hcl:
  #   bucket = "my-terraform-state"
  #   key    = "flame/terraform.tfstate"
  #   region = "us-east-1"
  backend "s3" {}
}

provider "aws" {
  region = var.aws_region

  default_tags {
    tags = {
      Project     = var.app_name
      Environment = var.environment
      ManagedBy   = "terraform"
    }
  }
}

