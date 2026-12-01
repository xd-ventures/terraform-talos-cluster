# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

variable "cluster_name" {
  description = "Prefix for project-local fixture resources."
  type        = string
}

variable "nodes" {
  description = "Stable node keys shared with talos-core. Both roles require an image class."
  type = map(object({
    hostname           = string
    role               = string
    node_class         = string
    flavor             = optional(string, "d2-4")
    install_generation = optional(string, "1")
  }))
  validation {
    condition     = alltrue([for n in values(var.nodes) : contains(["controlplane", "worker"], n.role)])
    error_message = "Use controlplane or worker for each node role."
  }
}

variable "machine_configurations" {
  description = "Per-node rendered Talos machine configuration for native Nova user_data."
  type        = map(string)
  sensitive   = true
}

variable "image_urls" {
  description = "Per-class OpenStack amd64 disk image URLs produced by talos-core."
  type        = map(string)
  validation {
    condition     = alltrue([for url in values(var.image_urls) : can(regex("^https://factory\\.talos\\.dev/image/[0-9a-f]{64}/v[0-9]+\\.[0-9]+\\.[0-9]+/openstack-amd64\\.(raw\\.(xz|zst)|qcow2)$", url))])
    error_message = "Use pinned Factory openstack-amd64 disk URLs."
  }
}

variable "identity_ready" {
  description = "Per-node cleanup handle returned by talos-core before provisioning."
  type        = map(string)
}

variable "external_network_name" {
  description = "OVH regional network providing public underlay addresses."
  type        = string
  default     = "Ext-Net"
}

variable "private_network_cidr" {
  description = "Optional IPv4 subnet for the provider-private comparison arm. Use a range distinct from pod, service, and tailnet ranges."
  type        = string
  default     = null
  validation {
    condition     = var.private_network_cidr == null ? true : can(cidrnetmask(var.private_network_cidr))
    error_message = "Provide an IPv4 CIDR."
  }
}

variable "fabric" {
  description = "Public underlay mesh transport. tailscale and kubespan allow their encrypted UDP listener on each member. private opens mesh ports only on the private network."
  type        = string
  validation {
    condition     = contains(["tailscale", "kubespan", "private"], var.fabric)
    error_message = "Use tailscale, kubespan or private."
  }
}

variable "tags" {
  description = "Ownership and expiry tags for the fixture sweeper."
  type        = set(string)
  default     = []
}

variable "zone" {
  description = "Provider-qualified site shared by this regional adapter's nodes, for example ovh-gra. Leave unset to omit topology labels."
  type        = string
  default     = null

  validation {
    condition     = var.zone == null ? true : can(regex("^[a-z0-9]([a-z0-9.-]{0,61}[a-z0-9])?$", var.zone))
    error_message = "Use a lowercase Kubernetes label value of up to 63 characters."
  }
}
