# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

mock_provider "vultr" {}
mock_provider "talos" {}

run "install_over_talos_api" {
  command = plan
  module { source = "./modules/node-vultr" }
  variables {
    hostname              = "example-seed"
    region                = "fra"
    plan                  = "vc2-2c-4gb"
    firewall_group_id     = "firewall-id"
    pxe_url               = "https://pxe.factory.talos.dev/pxe/example/v1.13.5/vultr-amd64"
    machine_configuration = "synthetic-machine-config"
    client_configuration  = { ca_certificate = "ca", client_certificate = "cert", client_key = "key" }
  }
  override_resource {
    target = vultr_reserved_ip.node
    values = { id = "ip-id", subnet = "192.0.2.10" }
  }
  override_resource {
    target = vultr_instance.node
    values = { id = "instance-id", main_ip = "192.0.2.10" }
  }
  assert {
    condition = vultr_reserved_ip.node.ip_type == "v4" && vultr_reserved_ip.node.region == vultr_instance.node.region && (
      vultr_instance.node.reserved_ip_id == "ip-id" && vultr_instance.node.firewall_group_id == "firewall-id" &&
      vultr_instance.node.os_id == 159 && vultr_instance.node.ipxe_chain_url == var.pxe_url
    )
    error_message = "Boot the custom OS from iPXE behind the requested firewall, with the reserved IPv4 as the primary address."
  }
  assert {
    condition = try(length(vultr_instance.node.user_data), 0) == 0 && (
      talos_machine_configuration_apply.install.machine_configuration_input == var.machine_configuration &&
      talos_machine_configuration_apply.install.node == "192.0.2.10" && output.public_ip == "192.0.2.10" &&
      output.replace_trigger_id == "instance-id" && output.provisioned_handle == "instance-id"
    )
    error_message = "Send the boot configuration through Talos and expose the reserved address and VM identity to the core."
  }
}
