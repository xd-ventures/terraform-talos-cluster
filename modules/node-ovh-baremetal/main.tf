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
  triggers_replace = [
    var.hostname,
    var.reinstall_generation,
    local.image_type,
    var.upgrade_mode == "reinstall" ? local.image_url : "in-place-upgrade",
  ]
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
