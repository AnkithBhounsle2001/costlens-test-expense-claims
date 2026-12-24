# The AKS cluster: Free tier, one node pool over zones 1 and 2, with KEDA, the application routing add-on (managed
# NGINX, internal only) and Container Insights. AKS builds and manages its own network, so no role assignments are needed.

resource "azurerm_kubernetes_cluster" "main" {
  name                      = "aks-${var.product}"
  resource_group_name       = local.resource_group_name
  location                  = var.location
  dns_prefix                = var.product
  node_resource_group       = "${local.resource_group_name}-nodes"
  sku_tier                  = "Free"
  kubernetes_version        = var.kubernetes_version
  automatic_upgrade_channel = "patch"
  node_os_upgrade_channel   = "NodeImage"
  tags                      = local.tags

  default_node_pool {
    name                        = "system"
    vm_size                     = var.node_size
    node_count                  = var.node_count
    auto_scaling_enabled        = false
    zones                       = ["1", "2"]
    os_disk_size_gb             = 32
    os_disk_type                = "Managed"
    temporary_name_for_rotation = "rotation"
    tags                        = local.tags

    upgrade_settings {
      max_surge                     = "10%"
      drain_timeout_in_minutes      = 0
      node_soak_duration_in_minutes = 0
    }
  }

  identity {
    type = "SystemAssigned"
  }

  network_profile {
    network_plugin      = "azure"
    network_plugin_mode = "overlay"
    load_balancer_sku   = "standard"
    outbound_type       = "loadBalancer"
  }

  workload_autoscaler_profile {
    keda_enabled = true
  }

  web_app_routing {
    dns_zone_ids             = []
    default_nginx_controller = "Internal"
  }

  oms_agent {
    log_analytics_workspace_id      = azurerm_log_analytics_workspace.main.id
    msi_auth_for_monitoring_enabled = true
  }
}

# Holds the app image, built in Azure for Arm (`az acr build --platform linux/arm64`). The cluster pulls with the admin
# credential as an image pull secret: the AcrPull role assignment needs more than Contributor.
resource "azurerm_container_registry" "main" {
  name                = "cr${replace(var.product, "-", "")}${local.suffix}"
  resource_group_name = local.resource_group_name
  location            = var.location
  sku                 = "Basic"
  admin_enabled       = true
  tags                = local.tags
}
