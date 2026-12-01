# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

terraform {
  required_version = ">= 1.6.0"
  required_providers {
    ovh = {
      source  = "ovh/ovh"
      version = "~> 2.10"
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
}
