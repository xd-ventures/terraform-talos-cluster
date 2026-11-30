# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

terraform {
  required_providers {
    openstack = {
      source  = "terraform-provider-openstack/openstack"
      version = "~> 3.0"
    }
    talos = {
      source  = "siderolabs/talos"
      version = "~> 0.12.0"
    }
    tailscale = {
      source  = "tailscale/tailscale"
      version = ">= 0.29.0, < 1.0"
    }
  }
  required_version = ">= 1.10.0"
  backend "s3" {}
}
