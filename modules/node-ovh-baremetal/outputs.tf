# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

output "public_ip" {
  description = "Address of the imported server, available before config injection."
  value       = ovh_dedicated_server.this.ip
}

output "provisioned_handle" {
  description = "Reinstall task ID. Device lookup and live apply consume this ordering dependency."
  value       = ovh_dedicated_server_reinstall_task.this.id
}

output "replace_trigger_id" {
  description = "Changes only on a fresh install of this node. Use this upstream of identity creation."
  value       = terraform_data.reinstall.id
}

output "topology_labels" {
  description = "Labels to pass into the matching talos-core node's topology_labels."
  value       = var.zone == null ? {} : { "topology.kubernetes.io/zone" = var.zone }
}
