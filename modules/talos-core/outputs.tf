# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

output "machine_configurations" {
  description = "Rendered machine configurations by node, ready for adapter config injection."
  sensitive   = true
  value       = { for k, n in data.talos_machine_configuration.node : k => n.machine_configuration }
}

output "image_urls" {
  description = "Class-keyed Image Factory disk URL for adapters."
  value       = { for k, c in data.talos_image_factory_urls.class : k => c.urls.disk_image }
}

output "network_boot_assets" {
  description = "Image Factory iPXE URL and matching on-disk installer image by node class."
  value = { for key, class in data.talos_image_factory_urls.class : key => {
    pxe_url         = class.urls.pxe
    installer_image = class.urls.installer
  } }
}

output "client_configuration" {
  description = "Talos client credentials for adapters that install through the Talos API before bootstrap."
  value       = talos_machine_secrets.this.client_configuration
  sensitive   = true
}

output "identity_ready" {
  description = "Cleanup completion handle by node for adapter config injection."
  value       = { for k, n in var.nodes : k => n.tailscale_hostname == "" ? "" : terraform_data.cleanup[k].id }
}

output "talosconfig" {
  description = "Talos CLI client configuration with control-plane endpoint fan-out."
  sensitive   = true
  value       = data.talos_client_configuration.this.talos_config
}

output "kubeconfig" {
  description = "Administrative Kubernetes configuration."
  sensitive   = true
  value       = talos_cluster_kubeconfig.this.kubeconfig_raw
}

output "schematic_ids" {
  description = "Image Factory schematic IDs by class."
  value       = { for k, c in talos_image_factory_schematic.class : k => c.id }
}

output "bootstrap_id" {
  description = "Seed bootstrap resource ID."
  value       = talos_machine_bootstrap.seed.id
}

output "devices" {
  description = "Registered tailnet device IDs and addresses by node with lookups enabled."
  value       = { for k, d in data.tailscale_device.node : k => { id = d.id, ip = d.addresses[0] } }
}

output "talos_health_checked" {
  description = "True when the requested provider health check completed."
  value       = length(data.talos_cluster_health.this) > 0
  depends_on  = [data.talos_cluster_health.this]
}
