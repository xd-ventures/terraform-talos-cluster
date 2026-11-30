# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

module "fixture" {
  providers = {
    openstack = openstack
    tailscale = tailscale
    talos     = talos
  }
  extensions         = var.extensions
  source             = "../../fixtures/publiccloud"
  controlplanes      = 1
  fixture_name       = var.fixture_name
  tailnet_dns_label  = var.tailnet_dns_label
  talos_version      = var.talos_version
  kubernetes_version = var.kubernetes_version
  upgrade_mode       = var.upgrade_mode
  genesis_image_url  = var.genesis_image_url
}
