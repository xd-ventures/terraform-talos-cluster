# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

output "public_ip" {
  description = "Reserved IPv4 used by the single control plane."
  value       = module.node.public_ip
}

output "talosconfig" {
  description = "Talos CLI credentials for the cluster."
  value       = module.cluster.talosconfig
  sensitive   = true
}

output "kubeconfig" {
  description = "Administrative Kubernetes client configuration."
  value       = module.cluster.kubeconfig
  sensitive   = true
}
