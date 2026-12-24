# Resource group, receipts and queue storage, and the database password.

resource "azurerm_resource_group" "main" {
  count    = var.create_resource_group ? 1 : 0
  name     = var.resource_group_name
  location = var.location
  tags     = local.tags
}

data "azurerm_resource_group" "existing" {
  count = var.create_resource_group ? 0 : 1
  name  = var.resource_group_name
}

# Globally unique names need a short suffix.
resource "random_string" "suffix" {
  length  = 5
  upper   = false
  special = false
}

locals {
  resource_group_name = var.create_resource_group ? azurerm_resource_group.main[0].name : data.azurerm_resource_group.existing[0].name
  resource_group_id   = var.create_resource_group ? azurerm_resource_group.main[0].id : data.azurerm_resource_group.existing[0].id
  suffix              = random_string.suffix.result
}

# Receipts, reports and the receipt job queue. The pods use the connection string: managed-identity access to storage
# would need a role assignment, which Contributor can't make.
resource "azurerm_storage_account" "main" {
  name                            = "st${replace(var.product, "-", "")}${local.suffix}"
  resource_group_name             = local.resource_group_name
  location                        = var.location
  account_tier                    = "Standard"
  account_replication_type        = "LRS"
  min_tls_version                 = "TLS1_2"
  allow_nested_items_to_be_public = false
  tags                            = local.tags
}

resource "azurerm_storage_container" "receipts" {
  name                  = "receipts"
  storage_account_id    = azurerm_storage_account.main.id
  container_access_type = "private"
}

resource "azurerm_storage_container" "reports" {
  name                  = "reports"
  storage_account_id    = azurerm_storage_account.main.id
  container_access_type = "private"
}

resource "azurerm_storage_queue" "receipt_jobs" {
  name               = "receipt-jobs"
  storage_account_id = azurerm_storage_account.main.id
}

# The in-cluster PostgreSQL password. deploy-app.ps1 puts it in a Kubernetes Secret; it is never written to a file.
resource "random_password" "database" {
  length  = 32
  special = false
}
