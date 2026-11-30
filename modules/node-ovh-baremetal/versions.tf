# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

terraform {
  required_version = ">= 1.6.0"
  required_providers {
    ovh = {
      source  = "ovh/ovh"
      version = "~> 2.10"
    }
  }
}
