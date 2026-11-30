# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

resource "terraform_data" "identity_generation" {
  for_each         = local.tailnet_nodes
  triggers_replace = var.replace_trigger_ids[each.key]
}

resource "terraform_data" "cleanup" {
  for_each         = local.tailnet_nodes
  triggers_replace = var.replace_trigger_ids[each.key]
  provisioner "local-exec" {
    command = "python3 \"$CLEANUP_SCRIPT\""
    environment = {
      CLEANUP_SCRIPT               = "${path.module}/scripts/tailscale-device-cleanup.py"
      TS_CLEANUP_HOSTNAME          = each.value.tailscale_hostname
      TS_CLEANUP_CLUSTER_HOSTNAMES = join(",", [for n in local.tailnet_nodes : n.tailscale_hostname])
    }
  }
}

resource "tailscale_tailnet_key" "node" {
  for_each            = local.tailnet_nodes
  reusable            = false
  ephemeral           = false
  preauthorized       = true
  expiry              = 3600
  description         = replace(each.value.hostname, "-", "")
  tags                = var.tailscale_tags
  recreate_if_invalid = "never"
  lifecycle {
    replace_triggered_by = [terraform_data.identity_generation[each.key]]
  }
}

data "tailscale_device" "node" {
  for_each = local.tailnet_nodes
  hostname = each.value.tailscale_hostname
  wait_for = "600s"
  lifecycle {
    precondition {
      condition     = length(var.provisioned_handles[each.key]) > 0
      error_message = "Wait for the adapter's provisioned handle before looking up the new identity."
    }
  }
}
