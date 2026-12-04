provider "azurerm" {
  features {
    key_vault {
      purge_soft_delete_on_destroy    = true
      recover_soft_deleted_key_vaults = true
    }
  }
}

data "azurerm_client_config" "current" {}

resource "azurerm_resource_group" "ohlad_rg" {
  name     = "ohlad-production-rg"
  location = var.azure_location
}

# 1. User-Assigned Managed Identity
resource "azurerm_user_assigned_identity" "ohlad_identity" {
  name                = "ohlad-workload-identity"
  resource_group_name = azurerm_resource_group.ohlad_rg.name
  location            = azurerm_resource_group.ohlad_rg.location
}

# 2. Azure Key Vault
resource "azurerm_key_vault" "ohlad_kv" {
  name                        = "ohlad-prod-kv-${random_id.kv_suffix.hex}"
  location                    = azurerm_resource_group.ohlad_rg.location
  resource_group_name         = azurerm_resource_group.ohlad_rg.name
  tenant_id                   = data.azurerm_client_config.current.tenant_id
  sku_name                    = "standard"
  enable_rbac_authorization   = true
}

resource "random_id" "kv_suffix" {
  byte_length = 4
}

# 3. RBAC Role Assignment: Grant the Managed Identity access to read secrets
resource "azurerm_role_assignment" "kv_secrets_user" {
  scope                = azurerm_key_vault.ohlad_kv.id
  role_definition_name = "Key Vault Secrets User"
  principal_id         = azurerm_user_assigned_identity.ohlad_identity.principal_id
}

# Add current user as Secrets Officer to create the initial secrets
resource "azurerm_role_assignment" "kv_secrets_officer" {
  scope                = azurerm_key_vault.ohlad_kv.id
  role_definition_name = "Key Vault Secrets Officer"
  principal_id         = data.azurerm_client_config.current.object_id
}

# 4. Secrets
# Note: Azure Key Vault secret names cannot contain underscores.
# The backend AzureSecretsProvider automatically normalizes '_' to '-'.
resource "azurerm_key_vault_secret" "field_encryption_key" {
  name         = "FIELD-ENCRYPTION-KEY"
  value        = var.field_encryption_key
  key_vault_id = azurerm_key_vault.ohlad_kv.id
  depends_on   = [azurerm_role_assignment.kv_secrets_officer]
}

resource "azurerm_key_vault_secret" "slack_bot_token" {
  name         = "SLACK-BOT-TOKEN"
  value        = var.slack_bot_token
  key_vault_id = azurerm_key_vault.ohlad_kv.id
  depends_on   = [azurerm_role_assignment.kv_secrets_officer]
}

resource "azurerm_key_vault_secret" "database_url" {
  name         = "DATABASE-URL"
  value        = var.database_url
  key_vault_id = azurerm_key_vault.ohlad_kv.id
  depends_on   = [azurerm_role_assignment.kv_secrets_officer]
}

resource "azurerm_key_vault_secret" "secret_key" {
  name         = "SECRET-KEY"
  value        = var.django_secret_key
  key_vault_id = azurerm_key_vault.ohlad_kv.id
  depends_on   = [azurerm_role_assignment.kv_secrets_officer]
}
