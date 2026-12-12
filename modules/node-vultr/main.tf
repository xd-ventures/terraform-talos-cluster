# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

resource "vultr_reserved_ip" "node" {
  region  = var.region
  ip_type = "v4"
  label   = var.hostname
}

resource "vultr_instance" "node" {
  region            = var.region
  plan              = var.plan
  hostname          = var.hostname
  label             = var.hostname
  os_id             = 159 # Vultr Custom OS, used for iPXE chain boot.
  ipxe_chain_url    = var.pxe_url
  reserved_ip_id    = vultr_reserved_ip.node.id
  firewall_group_id = var.firewall_group_id

  lifecycle {
    # Keep the installed disk when the desired Talos release or schematic changes.
    # A new VM will use the current URL. The core owns upgrades of a running node.
    ignore_changes = [ipxe_chain_url]
  }
}

resource "talos_machine_configuration_apply" "install" {
  node                        = vultr_instance.node.main_ip
  client_configuration        = var.client_configuration
  machine_configuration_input = var.machine_configuration

  lifecycle {
    # The core applies later edits after bootstrap. A replacement VM needs a
    # fresh first apply even when it receives the same IP and configuration.
    ignore_changes       = [machine_configuration_input]
    replace_triggered_by = [vultr_instance.node.id]
  }
}
