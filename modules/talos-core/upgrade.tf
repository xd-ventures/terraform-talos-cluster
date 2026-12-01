# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

locals {
  upgrade_nodes = { for k, n in var.nodes : k => {
    role      = n.role
    address   = local.endpoints[k]
    version   = var.talos_version
    schematic = talos_image_factory_schematic.class[n.node_class].id
  } }
}

resource "terraform_data" "upgrade" {
  count = var.upgrade_mode == "upgrade" ? 1 : 0
  # Retain the single-node trigger tuple used by the original consumer.
  # The N-node identity also includes the stable node keys.
  triggers_replace = jsondecode(length(local.upgrade_nodes) == 1 ? jsonencode([
    for n in values(local.upgrade_nodes) : "factory.talos.dev/installer/${n.schematic}:${n.version}"
  ]) : jsonencode({ for k, n in local.upgrade_nodes : k => [n.version, n.schematic] }))
  depends_on = [talos_machine_bootstrap.seed]
  lifecycle {
    precondition {
      condition     = alltrue([for k in keys(var.nodes) : length(var.provisioned_handles[k]) > 0])
      error_message = "All nodes must be provisioned before starting a rolling upgrade."
    }
  }
  provisioner "local-exec" {
    command = "python3 \"$UPGRADE_SCRIPT\""
    environment = {
      UPGRADE_SCRIPT       = "${path.module}/scripts/rolling_upgrade.py"
      UPGRADE_NODES        = jsonencode(local.upgrade_nodes)
      NODE_TIMEOUT_MINUTES = tostring(var.node_timeout_minutes)
    }
  }
}
