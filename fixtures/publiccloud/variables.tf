# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

variable "controlplanes" {
  description = "Control-plane count for this e2e example."
  type        = number
  validation {
    condition     = contains([1, 3], var.controlplanes)
    error_message = "Use one or three control planes for Tier 1."
  }
}

variable "fixture_name" {
  description = "Unique per-run DNS label starting with e2e-. Used on cloud resources and devices."
  type        = string
  validation {
    condition     = can(regex("^e2e-[a-z0-9][a-z0-9-]{0,30}[a-z0-9]$", var.fixture_name))
    error_message = "Provide a unique lowercase e2e- DNS label (6–36 characters)."
  }
}

variable "tailnet_dns_label" {
  description = "MagicDNS suffix of the dedicated e2e tailnet without .ts.net."
  type        = string
  sensitive   = true
}

variable "talos_version" {
  description = "Desired Talos version, including the leading v."
  type        = string
  default     = "v1.13.5"
}

variable "kubernetes_version" {
  description = "Supported Kubernetes version for this fixture."
  type        = string
  default     = "1.36.2"
}

variable "upgrade_mode" {
  description = "Set upgrade after installing the initial version and saving talosconfig."
  type        = string
  default     = "reinstall"
}

variable "genesis_image_url" {
  description = "Boot disk URL captured from the initial apply for a staged upgrade."
  type        = string
  default     = null
}

variable "extensions" {
  description = "Official Talos extensions for the VM class. Keep the Tailscale extension when testing a schematic change."
  type        = list(string)
  default     = ["siderolabs/tailscale"]
  validation {
    condition     = contains(var.extensions, "siderolabs/tailscale")
    error_message = "The e2e fabric needs the Tailscale extension."
  }
}
