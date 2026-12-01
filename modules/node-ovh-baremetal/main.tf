# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

resource "ovh_dedicated_server" "this" {
  ovh_subsidiary = var.ovh_subsidiary
  monitoring     = var.monitoring_enabled
  state          = var.server_state
  lifecycle {
    ignore_changes = [display_name]
  }
}

locals {
  image_url  = var.use_raw_image ? var.disk_image : replace(var.disk_image, "/\\.raw\\.(xz|zst)$/", ".qcow2")
  image_type = var.use_raw_image ? "raw" : "qcow2"
}

resource "terraform_data" "reinstall" {
  # jsondecode preserves the original tuple's mixed element types (converting
  # it to list(string) would replace the imported server on the first plan).
  triggers_replace = jsondecode(var.adopted_reinstall_trigger == null ? jsonencode({
    hostname   = var.hostname
    generation = var.reinstall_generation
    image_type = local.image_type
    image      = var.upgrade_mode == "reinstall" ? local.image_url : "in-place-upgrade"
    }) : jsonencode(concat(var.adopted_reinstall_trigger,
    var.reinstall_generation == "1" ? [] : [var.reinstall_generation]
  )))

  lifecycle {
    # Old single-node state stored cluster-wide values in these tuple slots.
    # Preserve their recorded values on adoption. Cluster edits must never
    # become a reason to reinstall every node in an expanded cluster.
    # New installations use the named object above and have no numeric slots.
    ignore_changes = [
      triggers_replace[2],  # cluster name
      triggers_replace[4],  # cluster endpoint
      triggers_replace[6],  # cluster endpoint SANs
      triggers_replace[8],  # tailnet
      triggers_replace[11], # pod and service networks
      triggers_replace[12],
      triggers_replace[13], # tailnet address ranges
      triggers_replace[14],
      triggers_replace[17], # endpoint host entry
    ]
  }
}

resource "ovh_dedicated_server_reinstall_task" "this" {
  service_name = ovh_dedicated_server.this.service_name
  os           = "byoi_64"

  customizations {
    hostname               = var.hostname
    image_url              = local.image_url
    image_type             = local.image_type
    efi_bootloader_path    = "\\EFI\\BOOT\\BOOTX64.EFI"
    config_drive_user_data = base64encode(var.machine_configuration)
    config_drive_metadata = {
      instance-id    = "${var.hostname}-${terraform_data.reinstall.id}"
      local-hostname = var.hostname
    }
  }

  lifecycle {
    # OVH marks image_url ForceNew. Image changes go through reinstall or
    # staged upgrades according to upgrade_mode. A consumed auth key must
    # never replace a server by changing the rendered config.
    ignore_changes = [
      customizations[0].config_drive_user_data,
      customizations[0].image_url,
    ]
    replace_triggered_by = [terraform_data.reinstall]

    precondition {
      condition     = var.identity_ready != null && length(trimspace(var.machine_configuration)) > 0
      error_message = "Node identity cleanup must finish and the rendered machine configuration must be nonempty."
    }
  }
}
