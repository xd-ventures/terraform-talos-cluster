# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

output "public_ips" {
  description = "IPv4 underlay addresses allocated before Nova consumes machine configs."
  value       = { for key, port in openstack_networking_port_v2.public : key => one([for ip in port.all_fixed_ips : ip if can(cidrnetmask("${ip}/32"))]) }
  sensitive   = true
}

output "provisioned_handles" {
  description = "Per-node Nova instance IDs. Wait on this output before bootstrap."
  value       = { for key, instance in openstack_compute_instance_v2.node : key => instance.id }
  sensitive   = true
}

output "replace_trigger_ids" {
  description = "Per-node installation generation, available before config injection and key creation."
  value       = { for key, generation in terraform_data.generation : key => generation.id }
  sensitive   = true
}

output "topology_labels" {
  description = "Labels by node key, available before config rendering and instance creation."
  value       = { for key in keys(var.nodes) : key => var.zone == null ? {} : { "topology.kubernetes.io/zone" = var.zone } }
}
