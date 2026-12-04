output "ohlad_secrets_arn" {
  value = aws_secretsmanager_secret.ohlad_secrets.arn
}

output "ohlad_workload_role_arn" {
  value = aws_iam_role.ohlad_workload_role.arn
}
