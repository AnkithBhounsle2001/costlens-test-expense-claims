output "resource_group" {
  value = local.resource_group_name
}

output "cluster_name" {
  value = azurerm_kubernetes_cluster.main.name
}

output "registry_name" {
  value = azurerm_container_registry.main.name
}

output "registry_login_server" {
  value = azurerm_container_registry.main.login_server
}

output "registry_username" {
  value     = azurerm_container_registry.main.admin_username
  sensitive = true
}

output "registry_password" {
  value     = azurerm_container_registry.main.admin_password
  sensitive = true
}

output "storage_connection_string" {
  value     = azurerm_storage_account.main.primary_connection_string
  sensitive = true
}

output "database_password" {
  value     = random_password.database.result
  sensitive = true
}

output "tags" {
  value = local.tags
}
