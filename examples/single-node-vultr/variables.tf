# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

variable "operator_ipv4" {
  description = "Public IPv4 of the host running OpenTofu, talosctl and kubectl. Only this /32 receives management access."
  type        = string
  validation {
    condition     = can(cidrnetmask("${var.operator_ipv4}/32"))
    error_message = "Supply a single IPv4 address without a prefix length."
  }
}

variable "cluster_name" {
  description = "Unique DNS label for the single control plane and its Vultr resources."
  type        = string
  default     = "talos-vultr"
}

variable "region" {
  description = "Vultr region for the example."
  type        = string
  default     = "fra"
}

variable "plan" {
  description = "Vultr Cloud Compute plan. The default has two vCPUs and 4 GiB RAM."
  type        = string
  default     = "vc2-2c-4gb"
}

variable "talos_version" {
  description = "Talos release for the network boot and disk installer."
  type        = string
  default     = "v1.13.5"
}

variable "kubernetes_version" {
  description = "Kubernetes release supported by the selected Talos version."
  type        = string
  default     = "1.36.2"
}
