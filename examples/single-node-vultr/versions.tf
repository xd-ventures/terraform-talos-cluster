# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

terraform {
  required_version = ">= 1.10.0"
  required_providers {
    vultr = {
      source  = "vultr/vultr"
      version = "~> 2.34"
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
