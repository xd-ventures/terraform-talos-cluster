# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

locals {
  # Helm expects the link MTU. Cilium subtracts IPv4 VXLAN overhead for Pod routes.
  cilium_settings = compact([
    var.cluster_id == null ? "" : "cluster.id=${var.cluster_id}",
    var.cilium_mtu != null ? "MTU=${var.cilium_mtu}" : var.fabric == "tailscale" ? "MTU=1280" : "",
    contains(["tailscale", "kubespan"], var.fabric) ? "bpf.masquerade=false" : "",
    contains(["tailscale", "kubespan"], var.fabric) ? "bpf.hostLegacyRouting=true" : "",
  ])
}
