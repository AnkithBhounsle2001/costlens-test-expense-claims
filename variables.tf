variable "subscription_id" {
  description = "The only Azure subscription this may be deployed to."
  type        = string

  validation {
    condition     = can(regex("^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", var.subscription_id))
    error_message = "subscription_id must be a subscription ID like 00000000-0000-0000-0000-000000000000."
  }
}

variable "location" {
  description = "Azure region."
  type        = string
  default     = "centralindia"
}

variable "create_resource_group" {
  description = "Set to false to use an existing resource group, for example when your access covers only that group."
  type        = bool
  default     = true
}

variable "resource_group_name" {
  description = "Resource group for this architecture. Each architecture gets its own finops-costlens-<architecture> group."
  type        = string
  default     = "finops-costlens-expense-claims"
}

variable "budget_email" {
  description = "Who gets the monthly cost alert."
  type        = string

  validation {
    condition     = can(regex("^[^@ ]+@[^@ ]+\\.[^@ ]+$", var.budget_email))
    error_message = "budget_email must be an email address."
  }
}

variable "monthly_budget" {
  description = "Monthly budget for the resource group, in the subscription's billing currency."
  type        = number
  default     = 20000

  validation {
    condition     = var.monthly_budget > 0
    error_message = "monthly_budget must be more than 0."
  }
}

variable "kubernetes_version" {
  description = "AKS Kubernetes version (minor). Patches are applied automatically."
  type        = string
  default     = "1.36"
}

variable "node_size" {
  description = "Size of each cluster node. Arm-based sizes run Arm images, see README.md."
  type        = string
  default     = "Standard_D2pls_v6"
}

variable "node_count" {
  description = "Number of nodes in the cluster's node pool, spread over zones 1 and 2."
  type        = number
  default     = 2

  validation {
    condition     = var.node_count >= 1 && var.node_count <= 4
    error_message = "node_count must be 1 to 4."
  }
}

# Mandatory tags. Every resource that supports tags gets all of them.

variable "env" {
  description = "Tag env."
  type        = string
  default     = "prod"

  validation {
    condition     = contains(["prod", "stage", "dev", "sandbox"], var.env)
    error_message = "env must be prod, stage, dev or sandbox."
  }
}

variable "owner" {
  description = "Tag owner: a username, team name or team email."
  type        = string
  default     = "ankith"

  validation {
    condition     = length(trimspace(var.owner)) > 0
    error_message = "owner must not be empty."
  }
}

variable "product" {
  description = "Tag product, also the start of every resource name. Must be different for each architecture."
  type        = string
  default     = "expense-claims"

  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{2,30}$", var.product))
    error_message = "product must be 3 to 31 lower-case letters, digits or hyphens, starting with a letter."
  }
}

variable "cost_center" {
  description = "Tag cost-center: finance department or budget code."
  type        = string
  default     = "cc-101"

  validation {
    condition     = length(trimspace(var.cost_center)) > 0
    error_message = "cost_center must not be empty."
  }
}

variable "backup" {
  description = "Tag backup."
  type        = bool
  default     = false
}

variable "auto_stop" {
  description = "Tag auto-stop, for non-production off-hours."
  type        = bool
  default     = false
}

variable "expiration_date" {
  description = "Tag expiration-date: YYYY-MM-DD or never."
  type        = string
  default     = "never"

  validation {
    condition     = var.expiration_date == "never" || (can(regex("^[0-9]{4}-[0-9]{2}-[0-9]{2}$", var.expiration_date)) && can(formatdate("YYYY", "${var.expiration_date}T00:00:00Z")))
    error_message = "expiration_date must be a date like 2027-03-31, or never."
  }
}

locals {
  tags = {
    env             = var.env
    owner           = var.owner
    product         = var.product
    cost-center     = var.cost_center
    backup          = tostring(var.backup)
    managed-by      = "terraform"
    auto-stop       = tostring(var.auto_stop)
    expiration-date = var.expiration_date
  }
}
