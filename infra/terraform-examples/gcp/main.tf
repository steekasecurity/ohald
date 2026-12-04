provider "google" {
  project = var.gcp_project_id
  region  = var.gcp_region
}

# 1. GCP Secret Manager Secret
resource "google_secret_manager_secret" "ohlad_secrets" {
  secret_id = "ohlad-production-secrets"

  replication {
    auto {}
  }
}

resource "google_secret_manager_secret_version" "ohlad_secrets_version" {
  secret      = google_secret_manager_secret.ohlad_secrets.id
  secret_data = jsonencode({
    FIELD_ENCRYPTION_KEY = var.field_encryption_key,
    SLACK_BOT_TOKEN      = var.slack_bot_token,
    DATABASE_URL         = var.database_url,
    SECRET_KEY           = var.django_secret_key
  })
}

# 2. GCP IAM Service Account
resource "google_service_account" "ohlad_sa" {
  account_id   = "ohlad-workload-sa"
  display_name = "Ohlad Application Service Account"
}

# 3. Grant Secret Accessor Role
resource "google_secret_manager_secret_iam_member" "secret_accessor" {
  secret_id = google_secret_manager_secret.ohlad_secrets.id
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${google_service_account.ohlad_sa.email}"
}

# 4. Workload Identity Binding (Mapping K8s SA to GCP SA)
resource "google_service_account_iam_member" "workload_identity_binding" {
  service_account_id = google_service_account.ohlad_sa.name
  role               = "roles/iam.workloadIdentityUser"
  member             = "serviceAccount:${var.gcp_project_id}.svc.id.goog[${var.k8s_namespace}/${var.k8s_service_account}]"
}
