# Least-Privilege GCP Project IAM Connector Role for Ohlad

variable "gcp_project_id" {
  type = string
}

variable "enable_write_actions" {
  type    = bool
  default = false
}

resource "google_service_account" "ohlad_gcp_connector" {
  project      = var.gcp_project_id
  account_id   = "ohlad-iam-connector"
  display_name = "Ohlad GCP IAM Access Review Connector"
}

resource "google_project_iam_custom_role" "ohlad_iam_role" {
  project     = var.gcp_project_id
  role_id     = "ohladIamConnector"
  title       = "Ohlad IAM Connector"
  description = "Least-privilege IAM policy and service account reader (with optional setIamPolicy)"
  permissions = concat(
    [
      "resourcemanager.projects.get",
      "resourcemanager.projects.getIamPolicy",
      "iam.serviceAccounts.list"
    ],
    var.enable_write_actions ? ["resourcemanager.projects.setIamPolicy"] : []
  )
}

resource "google_project_iam_member" "bind_connector" {
  project = var.gcp_project_id
  role    = google_project_iam_custom_role.ohlad_iam_role.id
  member  = "serviceAccount:${google_service_account.ohlad_gcp_connector.email}"
}
