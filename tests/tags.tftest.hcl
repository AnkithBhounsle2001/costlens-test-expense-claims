# Checks the mandatory tags and the cluster settings. Azure is mocked, so no subscription is needed.
mock_provider "azurerm" {
  override_during = plan

  mock_data "azurerm_resource_group" {
    defaults = {
      id = "/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/rg"
    }
  }

  mock_resource "azurerm_resource_group" {
    defaults = {
      id = "/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/rg"
    }
  }

  mock_resource "azurerm_storage_account" {
    defaults = {
      id = "/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/rg/providers/Microsoft.Storage/storageAccounts/st"
    }
  }

  mock_resource "azurerm_log_analytics_workspace" {
    defaults = {
      id = "/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/rg/providers/Microsoft.OperationalInsights/workspaces/log"
    }
  }

  mock_resource "azurerm_kubernetes_cluster" {
    defaults = {
      id = "/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/rg/providers/Microsoft.ContainerService/managedClusters/aks"
    }
  }

  mock_resource "azurerm_monitor_data_collection_rule" {
    defaults = {
      id = "/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/rg/providers/Microsoft.Insights/dataCollectionRules/dcr"
    }
  }
}

variables {
  subscription_id = "00000000-0000-0000-0000-000000000000"
  budget_email    = "someone@example.com"
}

run "all_mandatory_tags_are_set" {
  command = plan

  assert {
    condition = toset(keys(output.tags)) == toset([
      "env", "owner", "product", "cost-center", "backup", "managed-by", "auto-stop", "expiration-date"
    ])
    error_message = "The set of mandatory tags changed."
  }

  assert {
    condition = alltrue([for tags in [
      azurerm_resource_group.main[0].tags,
      azurerm_storage_account.main.tags,
      azurerm_log_analytics_workspace.main.tags,
      azurerm_monitor_data_collection_rule.containers.tags,
      azurerm_container_registry.main.tags,
      azurerm_kubernetes_cluster.main.tags,
      azurerm_kubernetes_cluster.main.default_node_pool[0].tags,
    ] : tomap(tags) == tomap(output.tags)])
    error_message = "A resource is missing the mandatory tags."
  }
}

run "cluster_is_free_tier_internal_and_monitored" {
  command = plan

  assert {
    condition     = azurerm_kubernetes_cluster.main.sku_tier == "Free"
    error_message = "The cluster isn't on the Free tier."
  }

  assert {
    condition     = toset(azurerm_kubernetes_cluster.main.default_node_pool[0].zones) == toset(["1", "2"]) && !azurerm_kubernetes_cluster.main.default_node_pool[0].auto_scaling_enabled
    error_message = "The node pool isn't spread over zones 1 and 2 with a fixed size."
  }

  assert {
    condition     = azurerm_kubernetes_cluster.main.web_app_routing[0].default_nginx_controller == "Internal"
    error_message = "The ingress controller could get a public IP."
  }

  assert {
    condition     = azurerm_kubernetes_cluster.main.workload_autoscaler_profile[0].keda_enabled
    error_message = "KEDA is off, so the worker can't scale on the queue."
  }

  assert {
    condition     = azurerm_kubernetes_cluster.main.oms_agent[0].msi_auth_for_monitoring_enabled && azurerm_monitor_data_collection_rule_association.containers.target_resource_id == azurerm_kubernetes_cluster.main.id
    error_message = "Container Insights isn't collecting from the cluster."
  }

  assert {
    condition     = contains(azurerm_monitor_data_collection_rule.containers.data_flow[0].streams, "Microsoft-Perf")
    error_message = "Pod CPU and memory use isn't collected."
  }

  assert {
    condition     = azurerm_container_registry.main.sku == "Basic" && !azurerm_storage_account.main.allow_nested_items_to_be_public
    error_message = "Registry or storage settings changed."
  }
}

run "node_count_is_checked" {
  command = plan

  variables {
    node_count = 0
  }

  expect_failures = [var.node_count]
}

run "existing_resource_group_can_be_used" {
  command = plan

  variables {
    create_resource_group = false
  }

  assert {
    condition     = length(azurerm_resource_group.main) == 0
    error_message = "A resource group is still created."
  }
}

run "unknown_env_is_refused" {
  command = plan

  variables {
    env = "test"
  }

  expect_failures = [var.env]
}

run "bad_subscription_is_refused" {
  command = plan

  variables {
    subscription_id = "my-subscription"
  }

  expect_failures = [var.subscription_id]
}
