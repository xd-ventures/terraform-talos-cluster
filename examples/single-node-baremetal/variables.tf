# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

variable "hostname" {
  description = "Stable machine and Tailscale hostname."
  type        = string
  default     = "example-talos"
}

variable "ovh_subsidiary" {
  description = "Subsidiary where the existing server was ordered."
  type        = string
  default     = "FR"
}

variable "cluster_endpoint" {
  description = "Required stable Kubernetes API URL. Typically the single-node tailnet FQDN."
  type        = string
}

variable "tailnet" {
  description = "DNS suffix of the tailnet before .ts.net."
  type        = string
}

variable "talos_version" {
  description = "Supported Talos release with v prefix."
  type        = string
  default     = "v1.13.5"
}

variable "upgrade_mode" {
  description = "Lifecycle mode for both the adapter and the core."
  type        = string
  default     = "upgrade"
}

variable "extensions" {
  description = "Ordered Image Factory extensions, preserved from a previous installation on migration."
  type        = list(string)
  default     = ["siderolabs/amd-ucode", "siderolabs/zfs", "siderolabs/tailscale"]
}

variable "kernel_args" {
  description = "Ordered schematic kernel arguments."
  type        = list(string)
  default     = []
}

variable "storage_label_key" {
  description = "Label shared by the pool Job and StorageClass. Null for nodes without a pool."
  type        = string
  default     = null
}

variable "pool_name" {
  description = "Name of the ZFS mirror selected by the storage label."
  type        = string
  default     = "tank"
}

variable "config_patches" {
  description = "Additional consumer-owned Talos patches for volume configuration and backup API permissions."
  type        = list(string)
  default     = []
}

variable "inline_manifests" {
  description = "Additional non-secret storage and backup manifests from the consumer."
  type        = list(object({ name = string, contents = string }))
  default     = []
}
