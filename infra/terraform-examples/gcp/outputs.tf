output "ohlad_service_account_email" {
  value = google_service_account.ohlad_sa.email
}

output "ohlad_secret_id" {
  value = google_secret_manager_secret.ohlad_secrets.id
}
