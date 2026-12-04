# Scoped Cloudflare Account Members + Zero Trust API Token for Ohlad
# Requires hashicorp/cloudflare >= 4.0

variable "cloudflare_account_id" {
  type = string
}

data "cloudflare_api_token_permission_groups" "all" {}

resource "cloudflare_api_token" "ohlad_connector" {
  name = "Ohlad Access Review & Offboarding Token"

  policy {
    permission_groups = [
      data.cloudflare_api_token_permission_groups.all.account["Account Settings Read"],
      data.cloudflare_api_token_permission_groups.all.account["Access: Organizations, Identity Providers, and Groups Write"],
    ]
    resources = {
      "com.cloudflare.api.account.${var.cloudflare_account_id}" = "*"
    }
  }
}
