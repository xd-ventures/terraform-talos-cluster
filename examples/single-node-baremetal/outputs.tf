# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

output "kubeconfig" {
  description = "Administrative kubeconfig for the example."
  value       = module.core.kubeconfig
  sensitive   = true
}

output "talosconfig" {
  description = "Administrative talosconfig for the example."
  value       = module.core.talosconfig
  sensitive   = true
}
