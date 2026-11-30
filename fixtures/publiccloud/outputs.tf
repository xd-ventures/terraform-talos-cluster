# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

output "talosconfig" {
  description = "Fixture Talos CLI credentials."
  value       = module.core.talosconfig
  sensitive   = true
}

output "kubeconfig" {
  description = "Fixture Kubernetes client credentials."
  value       = module.core.kubeconfig
  sensitive   = true
}

output "image_url" {
  description = "Desired Factory boot image URL. Capture before an upgrade."
  value       = module.core.image_urls["vm"]
}

output "instance_ids" {
  description = "Per-node Nova IDs to verify in-place upgrades preserve the VMs."
  value       = module.nodes.provisioned_handles
  sensitive   = true
}
