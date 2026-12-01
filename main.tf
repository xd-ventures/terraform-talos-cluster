# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

# The caller selects its infrastructure provider by composing an adapter
# beside this module. Keep early-generation and post-install edges separate.
module "core" {
  source = "./modules/talos-core"

  providers = {
    talos     = talos
    tailscale = tailscale
  }

  nodes                              = var.nodes
  node_classes                       = var.node_classes
  cluster_endpoint                   = var.cluster_endpoint
  bootstrap_node                     = var.bootstrap_node
  public_ips                         = var.public_ips
  provisioned_handles                = var.provisioned_handles
  replace_trigger_ids                = var.replace_trigger_ids
  cluster_name                       = var.cluster_name
  talos_version                      = var.talos_version
  kubernetes_version                 = var.kubernetes_version
  cilium_cli_image                   = var.cilium_cli_image
  cilium_version                     = var.cilium_version
  tailscale_tailnet                  = var.tailscale_tailnet
  tailscale_tags                     = var.tailscale_tags
  tailscale_extra_args               = var.tailscale_extra_args
  pod_network_cidr                   = var.pod_network_cidr
  service_network_cidr               = var.service_network_cidr
  tailscale_ipv4_cidr                = var.tailscale_ipv4_cidr
  tailscale_ipv6_cidr                = var.tailscale_ipv6_cidr
  cilium_enabled                     = var.cilium_enabled
  allow_scheduling_on_control_planes = var.allow_scheduling_on_control_planes
  inline_manifests                   = var.inline_manifests
  upgrade_mode                       = var.upgrade_mode
  node_timeout_minutes               = var.node_timeout_minutes
  enable_firewall                    = var.enable_firewall
  fabric                             = var.fabric
  etcd_extra_args                    = var.etcd_extra_args
  etcd_advertised_subnets            = var.etcd_advertised_subnets
  etcd_listen_subnets                = var.etcd_listen_subnets
  kubelet_node_ip_valid_subnets      = var.kubelet_node_ip_valid_subnets
  cluster_id                         = var.cluster_id
  cilium_mtu                         = var.cilium_mtu
  tailscale_tun_mode                 = var.tailscale_tun_mode
  node_cidrs                         = var.node_cidrs
  firewall_extra_rules               = var.firewall_extra_rules
  tailscale_ephemeral                = var.tailscale_ephemeral
  api_addresses                      = var.api_addresses
  client_endpoints                   = var.client_endpoints
  client_nodes                       = var.client_nodes
  verify_talos_health                = var.verify_talos_health
}
