# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

locals {
  hostname       = var.hostname
  storage_labels = var.storage_label_key == null ? {} : { (var.storage_label_key) = var.pool_name }
}

module "node" {
  providers             = { ovh = ovh }
  source                = "../../modules/node-ovh-baremetal"
  hostname              = local.hostname
  ovh_subsidiary        = var.ovh_subsidiary
  disk_image            = module.core.image_urls["baremetal"]
  machine_configuration = module.core.machine_configurations["seed"]
  identity_ready        = module.core.identity_ready["seed"]
  upgrade_mode          = var.upgrade_mode
}

module "core" {
  providers         = { talos = talos, tailscale = tailscale }
  source            = "../.."
  cluster_name      = local.hostname
  cluster_endpoint  = var.cluster_endpoint
  bootstrap_node    = "seed"
  talos_version     = var.talos_version
  upgrade_mode      = var.upgrade_mode
  tailscale_tailnet = var.tailnet
  enable_firewall   = true
  node_classes      = { baremetal = { extensions = var.extensions, kernel_args = var.kernel_args } }
  nodes = {
    seed = {
      hostname           = local.hostname
      role               = "controlplane"
      node_class         = "baremetal"
      tailscale_hostname = local.hostname
      topology_labels    = local.storage_labels
      config_patches = concat([yamlencode({
        machine = { kernel = { modules = [{ name = "zfs" }] } }
      })], var.config_patches)
    }
  }
  public_ips          = { seed = module.node.public_ip }
  provisioned_handles = { seed = module.node.provisioned_handle }
  replace_trigger_ids = { seed = module.node.replace_trigger_id }
  inline_manifests    = var.inline_manifests
}
