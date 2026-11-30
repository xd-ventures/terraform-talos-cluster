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
