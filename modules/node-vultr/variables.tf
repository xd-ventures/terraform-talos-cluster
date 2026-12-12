# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

variable "hostname" {
  description = "DNS-label hostname and label for the instance and reserved IPv4."
  type        = string
}

variable "region" {
  description = "Vultr region for both the instance and its reserved IPv4."
  type        = string
}

variable "plan" {
  description = "Vultr amd64 Cloud Compute plan with a local boot disk."
  type        = string
}

variable "firewall_group_id" {
  description = "Vultr firewall group attached at creation. Restrict Talos TCP 50000 to the provisioning host before boot."
  type        = string
  validation {
    condition     = length(trimspace(var.firewall_group_id)) > 0
    error_message = "Supply the ID of a configured Vultr firewall group."
  }
}

variable "pxe_url" {
  description = "HTTPS iPXE chain URL for the Vultr Talos platform. Used when creating the VM."
  type        = string
  validation {
    condition     = can(regex("^https://[^/[:space:]]+/[^[:space:]]+$", var.pxe_url))
    error_message = "Supply an HTTPS iPXE chain URL."
  }
}

variable "machine_configuration" {
  description = "Talos machine YAML for the first installation, including the target disk and installer image."
  type        = string
  sensitive   = true
}

variable "client_configuration" {
  description = "Talos client credentials from the core for applying the first machine configuration."
  type = object({
    ca_certificate     = string
    client_certificate = string
    client_key         = string
  })
  sensitive = true
}
