variable "aws_region" {
  type        = string
  default     = "us-east-1"
  description = "AWS region hosting Secrets Manager and workload IAM role"
}

variable "field_encryption_key" {
  type        = string
  sensitive   = true
  description = "32-byte URL-safe base64 Fernet encryption key"
}

variable "slack_bot_token" {
  type        = string
  sensitive   = true
  default     = ""
  description = "Optional Slack Bot OAuth token (xoxb-...)"
}

variable "database_url" {
  type        = string
  sensitive   = true
  description = "PostgreSQL connection string"
}

variable "django_secret_key" {
  type        = string
  sensitive   = true
  description = "Django cryptographic signing key"
}

variable "oidc_provider_arn" {
  type        = string
  description = "EKS or GitLab OIDC provider ARN"
}

variable "oidc_provider_url" {
  type        = string
  description = "OIDC provider host/path without https://"
}

variable "k8s_namespace" {
  type        = string
  default     = "ohlad"
}

variable "k8s_service_account" {
  type        = string
  default     = "ohlad-backend"
}
