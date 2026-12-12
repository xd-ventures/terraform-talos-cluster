# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

# This example has no tailnet nodes. OpenTofu only configures a provider
# instance when a resource needs it, so no Tailscale credential is required.
# TFLint does not resolve the indexed provider reference on module.cluster.
# tflint-ignore: terraform_unused_declarations
provider "tailscale" {
  alias    = "optional"
  for_each = {}
}

resource "vultr_firewall_group" "node" {
  description = var.cluster_name
}

resource "vultr_firewall_rule" "management" {
  for_each          = toset(["50000", "6443"])
  firewall_group_id = vultr_firewall_group.node.id
  ip_type           = "v4"
  protocol          = "tcp"
  port              = each.key
  subnet            = var.operator_ipv4
  subnet_size       = 32
}

module "node" {
  source = "../../modules/node-vultr"
  providers = {
    vultr = vultr
    talos = talos
  }

  hostname              = var.cluster_name
  region                = var.region
  plan                  = var.plan
  firewall_group_id     = vultr_firewall_group.node.id
  pxe_url               = module.cluster.network_boot_assets["vultr"].pxe_url
  machine_configuration = module.cluster.machine_configurations["seed"]
  client_configuration  = module.cluster.client_configuration
  depends_on            = [vultr_firewall_rule.management]
}

module "cluster" {
  source = "../.."
  providers = {
    talos     = talos
    tailscale = tailscale.optional["tailnet"]
  }

  cluster_name                       = var.cluster_name
  talos_version                      = var.talos_version
  kubernetes_version                 = var.kubernetes_version
  bootstrap_node                     = "seed"
  cluster_endpoint                   = "https://${module.node.public_ip}:6443"
  allow_scheduling_on_control_planes = true
  verify_talos_health                = true
  node_classes                       = { vultr = { platform = "vultr", extensions = [] } }
  nodes = {
    seed = {
      hostname   = var.cluster_name
      role       = "controlplane"
      node_class = "vultr"
      config_patches = [yamlencode({
        machine = { install = {
          disk  = "/dev/vda"
          image = module.cluster.network_boot_assets["vultr"].installer_image
        } }
      })]
    }
  }
  public_ips          = { seed = module.node.public_ip }
  replace_trigger_ids = { seed = module.node.replace_trigger_id }
  provisioned_handles = { seed = module.node.provisioned_handle }
}
