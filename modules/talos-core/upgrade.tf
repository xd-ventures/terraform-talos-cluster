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
  count            = var.upgrade_mode == "upgrade" ? 1 : 0
  triggers_replace = { for k, n in local.upgrade_nodes : k => [n.version, n.schematic] }
  depends_on       = [talos_machine_bootstrap.seed, terraform_data.provisioned]
  provisioner "local-exec" {
    command = "python3 \"$UPGRADE_SCRIPT\""
    environment = {
      UPGRADE_SCRIPT       = "${path.module}/scripts/rolling_upgrade.py"
      UPGRADE_NODES        = jsonencode(local.upgrade_nodes)
      NODE_TIMEOUT_MINUTES = tostring(var.node_timeout_minutes)
    }
  }
}
