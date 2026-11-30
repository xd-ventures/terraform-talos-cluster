# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

locals {
  nodes = {
    for index in range(var.controlplanes) : "cp${index + 1}" => {
      hostname           = "${var.fixture_name}-cp${index + 1}"
      tailscale_hostname = "${var.fixture_name}-cp${index + 1}"
      node_class         = "vm"
      role               = "controlplane"
    }
  }
}

module "core" {
  providers                     = { talos = talos, tailscale = tailscale }
  source                        = "../../modules/talos-core"
  cluster_name                  = var.fixture_name
  bootstrap_node                = "cp1"
  cluster_endpoint              = "https://${local.nodes.cp1.hostname}.${var.tailnet_dns_label}.ts.net:6443"
  nodes                         = local.nodes
  node_classes                  = { vm = { extensions = var.extensions } }
  public_ips                    = module.nodes.public_ips
  provisioned_handles           = module.nodes.provisioned_handles
  replace_trigger_ids           = module.nodes.replace_trigger_ids
  talos_version                 = var.talos_version
  kubernetes_version            = var.kubernetes_version
  upgrade_mode                  = var.upgrade_mode
  tailscale_tailnet             = var.tailnet_dns_label
  tailscale_tags                = ["tag:e2e-cp"]
  tailscale_ephemeral           = true
  enable_firewall               = true
  fabric                        = "tailscale"
  etcd_advertised_subnets       = ["100.64.0.0/10"]
  etcd_listen_subnets           = ["100.64.0.0/10"]
  kubelet_node_ip_valid_subnets = ["100.64.0.0/10"]
  node_cidrs                    = { controlplane = ["100.64.0.0/10"], worker = [] }
  etcd_extra_args               = { "listen-metrics-urls" = "http://127.0.0.1:2381" }
}

module "nodes" {
  providers    = { openstack = openstack }
  source       = "../../modules/node-ovh-publiccloud"
  cluster_name = var.fixture_name
  nodes        = local.nodes
  fabric       = "tailscale"
  # Preserve the initial boot image during a staged OS or schematic upgrade.
  image_urls             = var.genesis_image_url == null ? module.core.image_urls : { vm = var.genesis_image_url }
  machine_configurations = module.core.machine_configurations
  identity_ready         = module.core.identity_ready
  tags                   = ["talos-e2e", var.fixture_name]
}
