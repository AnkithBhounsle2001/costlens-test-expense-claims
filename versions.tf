terraform {
  required_version = ">= 1.10"

  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "~> 4.0"
    }
    random = {
      source  = "hashicorp/random"
      version = "~> 3.6"
    }
  }

  # Settings come from backend.hcl, see README.md.
  backend "azurerm" {}
}

# Terraform works only in this subscription, whichever one the Azure CLI has selected.
provider "azurerm" {
  subscription_id = var.subscription_id

  # Contributor can't register every provider; the README lists the ones this needs.
  resource_provider_registrations = "none"

  features {}
}
