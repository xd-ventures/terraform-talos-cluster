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

output "server_id" {
  description = "OVH service name of the imported server."
  value       = ovh_dedicated_server.this.service_name
}

output "server_name" {
  description = "Current OVH display name."
  value       = ovh_dedicated_server.this.display_name
}

output "server_state" {
  description = "Current state reported by OVH."
  value       = ovh_dedicated_server.this.state
}

output "installation_image" {
  description = "Resolved adapter-specific image URL."
  value       = local.image_url
}
