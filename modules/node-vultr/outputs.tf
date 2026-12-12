# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

output "public_ip" {
  description = "Reserved primary IPv4 available for endpoint and certificate generation before boot."
  value       = vultr_reserved_ip.node.subnet
}

output "replace_trigger_id" {
  description = "VM ID available before first configuration, for minting per-install node identity."
  value       = vultr_instance.node.id
}

output "provisioned_handle" {
  description = "VM ID after Talos accepted the initial configuration. Pass this to core bootstrap."
  value       = vultr_instance.node.id
  depends_on  = [talos_machine_configuration_apply.install]
}
