# Monthly cost alert for the resource group, in the subscription's billing currency.
resource "azurerm_consumption_budget_resource_group" "monthly" {
  name              = "${var.product}-monthly"
  resource_group_id = local.resource_group_id
  amount            = var.monthly_budget
  time_grain        = "Monthly"

  time_period {
    start_date = formatdate("YYYY-MM-01'T'00:00:00Z", plantimestamp())
  }

  notification {
    enabled        = true
    operator       = "GreaterThan"
    threshold      = 80
    threshold_type = "Actual"
    contact_emails = [var.budget_email]
  }

  # The start date is set once, at creation.
  lifecycle {
    ignore_changes = [time_period]
  }
}
