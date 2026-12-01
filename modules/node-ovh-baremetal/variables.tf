# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

variable "ovh_subsidiary" {
  description = "OVH subsidiary where the server was ordered (e.g., FR, DE, ES, GB, CA, US)"
  type        = string

  validation {
    condition     = contains(["ASIA", "AU", "CA", "CZ", "DE", "ES", "EU", "FI", "FR", "GB", "IE", "IN", "IT", "LT", "MA", "NL", "PL", "PT", "QC", "SG", "SN", "TN", "US", "WE", "WS"], var.ovh_subsidiary)
    error_message = "ovh_subsidiary must be a valid OVH subsidiary code (e.g., FR, DE, US, CA, GB)."
  }
}

variable "monitoring_enabled" {
  description = "Enable or disable OVH monitoring for the server"
  type        = bool
  default     = false # Typically disabled for Talos as it doesn't respond to OVH monitoring
}

variable "server_state" {
  description = "Desired state of the server (ok, disabled, etc.)"
  type        = string
  default     = "ok"
}

variable "hostname" {
  description = "Static machine hostname for this server and config drive."
  type        = string
  validation {
    condition     = can(regex("^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$", var.hostname))
    error_message = "Use a single lowercase DNS label as the hostname."
  }
}

variable "disk_image" {
  description = "Talos Image Factory OpenStack disk image URL for this node's schematic."
  type        = string
  validation {
    condition     = can(regex("^https://[^?#]+/openstack-amd64\\.raw\\.(xz|zst)$", var.disk_image))
    error_message = "The adapter boots amd64 UEFI servers from a Talos OpenStack image ending in .raw.xz or .raw.zst."
  }
}

variable "use_raw_image" {
  description = "Use compressed raw BYOI instead of qcow2."
  type        = bool
  default     = false
}

variable "upgrade_mode" {
  description = "In upgrade mode the cluster core handles version and schematic changes in place."
  type        = string
  default     = "reinstall"
  validation {
    condition     = contains(["upgrade", "reinstall"], var.upgrade_mode)
    error_message = "Set upgrade_mode to upgrade or reinstall."
  }
}

variable "reinstall_generation" {
  description = "Per-server installation generation. Advance only to request a fresh installation on this node."
  type        = string
  default     = "1"
}

variable "machine_configuration" {
  description = "Rendered machine configuration, including this node's single-use tailnet identity when enabled."
  type        = string
  sensitive   = true
}

variable "identity_ready" {
  description = "Per-node cleanup handle returned by talos-core. OVH reads the config drive after identity cleanup finishes."
  type        = string
  default     = ""
}

variable "zone" {
  description = "Optional provider-qualified site used for topology.kubernetes.io/zone, for example ovh-gra."
  type        = string
  default     = null
  validation {
    condition     = var.zone == null ? true : can(regex("^[a-z0-9]([a-z0-9.-]{0,61}[a-z0-9])?$", var.zone))
    error_message = "Use a lowercase Kubernetes label value of up to 63 characters."
  }
}

variable "adopted_reinstall_trigger" {
  description = "Original 19-field reinstall tuple for adopting a dedicated server from the pre-extraction module. New deployments leave it null."
  type = tuple([
    string, string, string, string, string, string, string, string, string, string,
    bool, string, string, string, string, string, string, string, bool
  ])
  default = null
}
