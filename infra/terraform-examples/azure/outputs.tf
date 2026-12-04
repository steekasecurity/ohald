output "key_vault_uri" {
  value = azurerm_key_vault.ohlad_kv.vault_uri
}

output "workload_identity_client_id" {
  value = azurerm_user_assigned_identity.ohlad_identity.client_id
}
