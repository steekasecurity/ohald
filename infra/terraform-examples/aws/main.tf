provider "aws" {
  region = var.aws_region
}

# 1. AWS Secrets Manager Secret
resource "aws_secretsmanager_secret" "ohlad_secrets" {
  name        = "ohlad-production-secrets"
  description = "Application secrets for the Ohlad Governance Platform"
}

resource "aws_secretsmanager_secret_version" "ohlad_secrets_version" {
  secret_id     = aws_secretsmanager_secret.ohlad_secrets.id
  secret_string = jsonencode({
    FIELD_ENCRYPTION_KEY = var.field_encryption_key,
    SLACK_BOT_TOKEN      = var.slack_bot_token,
    DATABASE_URL         = var.database_url,
    SECRET_KEY           = var.django_secret_key
  })
}

# 2. IAM Role for Service Accounts (IRSA) / ECS Task Role
# This allows the Ohlad application to read the secret WITHOUT long-lived credentials.
resource "aws_iam_role" "ohlad_workload_role" {
  name = "ohlad-workload-role"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Action = "sts:AssumeRoleWithWebIdentity"
        Effect = "Allow"
        Principal = {
          Federated = var.oidc_provider_arn # E.g., EKS OIDC Provider
        }
        Condition = {
          StringEquals = {
            "${var.oidc_provider_url}:sub" = "system:serviceaccount:${var.k8s_namespace}:${var.k8s_service_account}"
          }
        }
      }
    ]
  })
}

resource "aws_iam_policy" "ohlad_secrets_policy" {
  name        = "ohlad-secrets-policy"
  description = "Allows Ohlad to read its configuration secrets"

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Action = [
          "secretsmanager:GetSecretValue"
        ]
        Resource = aws_secretsmanager_secret.ohlad_secrets.arn
      }
    ]
  })
}

resource "aws_iam_role_policy_attachment" "ohlad_secrets_attach" {
  role       = aws_iam_role.ohlad_workload_role.name
  policy_arn = aws_iam_policy.ohlad_secrets_policy.arn
}
