# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

output "talosconfig" {
  description = "Fixture Talos CLI credentials."
  value       = module.fixture.talosconfig
  sensitive   = true
}

output "kubeconfig" {
  description = "Fixture Kubernetes client credentials."
  value       = module.fixture.kubeconfig
  sensitive   = true
}

output "image_url" {
  description = "Desired Factory boot image URL. Capture before an upgrade."
  value       = module.fixture.image_url
}

output "instance_ids" {
  description = "Per-node Nova IDs to verify in-place upgrades preserve the VMs."
  value       = module.fixture.instance_ids
  sensitive   = true
}
