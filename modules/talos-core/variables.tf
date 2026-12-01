# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

variable "nodes" {
  description = "Node inventory keyed by stable identity. Config patches apply before firewall documents. Supply stable pre-install values only."
  type = map(object({
    hostname           = string
    role               = string
    node_class         = string
    tailscale_hostname = optional(string, "")
    topology_labels    = optional(map(string), {})
    config_patches     = optional(list(string), [])
    cert_sans          = optional(list(string), [])
    lookup_tailnet_ip  = optional(bool, true)
  }))
  validation {
    condition     = length(var.nodes) > 0 && alltrue([for k, n in var.nodes : can(regex("^[a-z0-9][a-z0-9-]*$", k)) && can(regex("^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$", n.hostname)) && contains(["controlplane", "worker"], n.role)]) && length(distinct([for n in var.nodes : n.hostname])) == length(var.nodes)
    error_message = "Use unique DNS-label hostnames, stable lowercase node keys and a worker or controlplane role."
  }
  validation {
    condition     = length(distinct(compact([for n in var.nodes : n.tailscale_hostname]))) == length(compact([for n in var.nodes : n.tailscale_hostname]))
    error_message = "Each nonempty Tailscale hostname must be unique."
  }
}

variable "node_classes" {
  description = "Talos Image Factory inputs by node class. Include siderolabs/tailscale in the class for nodes using tailnet identity."
  type = map(object({
    extensions   = list(string)
    kernel_args  = optional(list(string), [])
    architecture = optional(string, "amd64")
    platform     = optional(string, "openstack")
  }))
  default = {
    baremetal = { extensions = ["siderolabs/amd-ucode", "siderolabs/zfs", "siderolabs/tailscale"] }
    vm        = { extensions = ["siderolabs/tailscale"] }
  }
}

variable "cluster_endpoint" {
  description = "Stable Kubernetes API URL selected before provisioning, shared by every node."
  type        = string
  validation {
    condition     = can(regex("^https://([a-zA-Z0-9.-]+|\\[[0-9a-fA-F:]+\\]):[0-9]+$", var.cluster_endpoint))
    error_message = "Supply a complete https://host:port endpoint without placeholders."
  }
}

variable "bootstrap_node" {
  description = "Key of the seed control plane for the first etcd bootstrap."
  type        = string
}

variable "public_ips" {
  description = "Address of each provisioned node used without tailnet lookup."
  type        = map(string)
}

variable "provisioned_handles" {
  description = "Adapter completion ID for each node. Referenced only by post-install operations."
  type        = map(string)
}

variable "replace_trigger_ids" {
  description = "Per-node fresh-install generation from each adapter. Must be available before config injection."
  type        = map(string)
}

variable "cluster_name" {
  description = "Name of the Kubernetes cluster"
  type        = string
}

variable "talos_version" {
  description = "Talos OS version to deploy (e.g., v1.12.0)"
  type        = string

  validation {
    condition     = can(regex("^v\\d+\\.\\d+\\.\\d+$", var.talos_version))
    error_message = "talos_version must be a semantic version prefixed with 'v' (e.g., v1.12.0)."
  }
}

variable "kubernetes_version" {
  description = "Kubernetes version for the generated machine configuration (bare semver, e.g. 1.36.2). Must be within talos_version's supported range. Changes apply in-place via talos_machine_configuration_apply — no reinstall."
  type        = string
  default     = "1.36.2"

  validation {
    condition     = can(regex("^\\d+\\.\\d+\\.\\d+$", var.kubernetes_version))
    error_message = "kubernetes_version must be a bare semantic version without 'v' prefix (e.g., 1.35.0)."
  }
}

variable "cilium_cli_image" {
  description = "Bootstrap and cleanup Job image containing the Cilium CLI, shell and kubectl. Pin its multi-platform index as repo:tag@sha256:digest."
  type        = string
  # renovate: datasource=docker depName=ghcr.io/xd-ventures/talos-cilium-installer
  default = "ghcr.io/xd-ventures/talos-cilium-installer:1@sha256:354258000ba613b46844ced1902833fcc0033cfdea320b3ca290d0ef8bcf196a"

  validation {
    condition     = can(regex("^[\\w./-]+:[\\w.-]+@sha256:[a-f0-9]{64}$", var.cilium_cli_image))
    error_message = "cilium_cli_image must be in repo:tag@sha256:<digest> form."
  }
}

variable "cilium_version" {
  description = "Cilium chart version installed (fresh bootstrap) or reconciled to (cilium upgrade on re-runs) by the install Job. Pinned so upgrades are deterministic instead of following the CLI's embedded default."
  type        = string
  # renovate: datasource=helm depName=cilium registryUrl=https://helm.cilium.io/
  default = "1.20.5"

  validation {
    condition     = can(regex("^\\d+\\.\\d+\\.\\d+$", var.cilium_version))
    error_message = "cilium_version must be a bare semantic version (e.g., 1.17.0)."
  }
}

variable "tailscale_tailnet" {
  description = "Tailnet name for ts.net DNS (e.g., 'tail1234' from hostname.tail1234.ts.net)"
  type        = string
  default     = ""
}

variable "tailscale_tags" {
  description = "Tags to apply to the Tailscale device via the generated auth key (e.g., ['tag:k8s-cluster'])"
  type        = list(string)
  default     = ["tag:k8s-cluster"]
}

variable "tailscale_extra_args" {
  description = "Extra environment entries for the Tailscale extension in TS_* KEY=VALUE form (e.g., [\"TS_ACCEPT_ROUTES=true\", \"TS_ADVERTISE_EXIT_NODE=true\"]). These are ExtensionServiceConfig environment variables, NOT CLI flags — flag-style values would be silently ignored by the extension."
  type        = list(string)
  default     = []

  validation {
    condition     = alltrue([for a in var.tailscale_extra_args : can(regex("^TS_[A-Z0-9_]+=", a))])
    error_message = "Each tailscale_extra_args entry must be a TS_* environment variable in KEY=VALUE form (e.g., TS_ACCEPT_ROUTES=true). CLI flags like --accept-routes are not supported by the Talos Tailscale extension."
  }
}

variable "pod_network_cidr" {
  description = "Pod network CIDR — wired into both the cluster config (podSubnets) and the firewall rules so they cannot disagree (#244). Choose before provisioning. Changing cluster CIDRs requires a separate migration."
  type        = string
  default     = "10.244.0.0/16"
}

variable "service_network_cidr" {
  description = "Kubernetes service network CIDR (ClusterIP range) — wired into both the cluster config (serviceSubnets) and the firewall rules so they cannot disagree (#244). Choose before provisioning. Changing cluster CIDRs requires a separate migration."
  type        = string
  default     = "10.96.0.0/12"
}

variable "tailscale_ipv4_cidr" {
  description = "Tailscale IPv4 CIDR range"
  type        = string
  default     = "100.64.0.0/10"
}

variable "tailscale_ipv6_cidr" {
  description = "Tailscale IPv6 CIDR range"
  type        = string
  default     = "fd7a:115c:a1e0::/48"
}

variable "cilium_enabled" {
  description = "Install Cilium through the control-plane inline manifests."
  type        = bool
  default     = true
}

variable "allow_scheduling_on_control_planes" {
  description = "Permit application pods to run on control-plane nodes."
  type        = bool
  default     = true
}

variable "inline_manifests" {
  description = "Additional non-secret consumer manifests. Storage and backup configuration belongs to the consumer."
  type        = list(object({ name = string, contents = string }))
  default     = []
}

variable "upgrade_mode" {
  description = "Use upgrade for staged Talos upgrades. In reinstall mode the adapter owns image changes."
  type        = string
  default     = "reinstall"
  validation {
    condition     = contains(["upgrade", "reinstall"], var.upgrade_mode)
    error_message = "Use reinstall or upgrade."
  }
}

variable "node_timeout_minutes" {
  description = "Timeout for each staged upgrade and cluster recovery check."
  type        = number
  default     = 30
  validation {
    condition     = var.node_timeout_minutes > 0 && floor(var.node_timeout_minutes) == var.node_timeout_minutes
    error_message = "Timeout must be a positive number of whole minutes."
  }
}

variable "enable_firewall" {
  description = "Apply Talos ingress filtering from first boot. Management requires a reachable tailnet identity."
  type        = bool
  default     = false
}

variable "fabric" {
  description = "Optional fabric selection: tailscale, kubespan, or private. An empty value keeps single-node behavior."
  type        = string
  default     = ""
  validation {
    condition     = contains(["", "tailscale", "kubespan", "private"], var.fabric)
    error_message = "Use an empty string, tailscale, kubespan or private."
  }
}

variable "etcd_extra_args" {
  description = "Identical etcd timing and other args on every control-plane member. Reboot for changes to take effect."
  type        = map(string)
  default     = {}
}

variable "etcd_advertised_subnets" {
  description = "Pin etcd peer addresses before the first multi-node join. Changing pins requires a reboot."
  type        = list(string)
  default     = []
}

variable "etcd_listen_subnets" {
  description = "Subnets on which etcd listens. Set before joining and reboot after changes."
  type        = list(string)
  default     = []
}

variable "kubelet_node_ip_valid_subnets" {
  description = "Subnets used to select the kubelet node IP. Pin before the first multi-node join."
  type        = list(string)
  default     = []
}

variable "cluster_id" {
  description = "Optional unique Cilium ClusterMesh cluster ID from 1 to 255. Requires distinct pod CIDRs."
  type        = number
  default     = null
  validation {
    condition     = var.cluster_id == null ? true : var.cluster_id >= 1 && var.cluster_id <= 255 && var.cluster_id == floor(var.cluster_id)
    error_message = "Use an integer in the range 1 to 255."
  }
}

variable "cilium_mtu" {
  description = "Underlying link MTU passed to Cilium. The Tailscale fabric defaults to 1280, yielding a 1230-byte IPv4 VXLAN Pod route."
  type        = number
  default     = null
  validation {
    condition     = var.cilium_mtu == null ? true : var.cilium_mtu >= 576 && var.cilium_mtu <= 65535 && floor(var.cilium_mtu) == var.cilium_mtu
    error_message = "Use an integer MTU from 576 to 65535."
  }
}

variable "tailscale_tun_mode" {
  description = "Enable host TUN mode on Tailscale nodes. Selecting the Tailscale fabric also enables this."
  type        = bool
  default     = false
}

variable "node_cidrs" {
  description = "Trusted node mesh CIDRs by role. Prefer per-node prefixes."
  type        = object({ controlplane = list(string), worker = list(string) })
  default     = { controlplane = [], worker = [] }
  validation {
    condition     = alltrue([for prefix in concat(var.node_cidrs.controlplane, var.node_cidrs.worker) : can(cidrhost(prefix, 0)) && !endswith(prefix, "/0")])
    error_message = "Node mesh CIDRs must be valid prefixes narrower than the default route."
  }
}

variable "firewall_extra_rules" {
  description = "Additional ingress allows selected by destination role."
  type        = list(object({ name = string, ports = list(string), protocol = string, subnets = list(string), roles = optional(set(string), ["controlplane", "worker"]) }))
  default     = []
}

variable "tailscale_ephemeral" {
  description = "Issue ephemeral single-use auth keys for disposable fixture nodes. Keep persistent nodes on durable identities."
  type        = bool
  default     = false
}

variable "api_addresses" {
  description = "Optional per-node API transport overrides. Keys not present use their discovered tailnet or public address."
  type        = map(string)
  default     = {}
}

variable "client_endpoints" {
  description = "Optional explicit endpoints for the generated talosconfig. Defaults to all control-plane addresses."
  type        = list(string)
  default     = []
}

variable "client_nodes" {
  description = "Optional explicit node targets in the generated talosconfig. Defaults to the inventory."
  type        = list(string)
  default     = []
}

variable "verify_talos_health" {
  description = "Run a post-bootstrap Talos service health check over the resolved management endpoints."
  type        = bool
  default     = false
}
