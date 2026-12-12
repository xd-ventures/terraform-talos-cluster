# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

output "machine_configurations" {
  description = "Rendered machine configurations by node, ready for adapter config injection."
  value       = module.core.machine_configurations
  sensitive   = true
}

output "image_urls" {
  description = "Class-keyed Image Factory disk URL for adapters."
  value       = module.core.image_urls
}

output "network_boot_assets" {
  description = "Image Factory iPXE URL and matching on-disk installer image by node class."
  value       = module.core.network_boot_assets
}

output "client_configuration" {
  description = "Talos client credentials for adapters that install through the Talos API before bootstrap."
  value       = module.core.client_configuration
  sensitive   = true
}

output "identity_ready" {
  description = "Cleanup completion handle by node for adapter config injection."
  value       = module.core.identity_ready
}

output "talosconfig" {
  description = "Talos CLI client configuration with control-plane endpoint fan-out."
  value       = module.core.talosconfig
  sensitive   = true
}

output "kubeconfig" {
  description = "Administrative Kubernetes configuration."
  value       = module.core.kubeconfig
  sensitive   = true
}

output "schematic_ids" {
  description = "Image Factory schematic IDs by class."
  value       = module.core.schematic_ids
}

output "bootstrap_id" {
  description = "Seed bootstrap resource ID."
  value       = module.core.bootstrap_id
}

output "devices" {
  description = "Registered tailnet device IDs and addresses by node with lookups enabled."
  value       = module.core.devices
}

output "talos_health_checked" {
  description = "True when the requested provider health check completed."
  value       = module.core.talos_health_checked
}
