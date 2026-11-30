# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

locals {
  loopback = "127.0.0.0/8"
  tailnet  = [var.tailscale_ipv4_cidr, var.tailscale_ipv6_cidr]
  mesh     = distinct(concat(var.node_cidrs.controlplane, var.node_cidrs.worker))
  pod      = var.pod_network_cidr

  # Preserve the order and types of the original single-node control-plane
  # documents. In particular Talos port ranges are strings and ports numbers.
  base_rules = [
    { name = "talos-api", ports = [50000], protocol = "tcp", subnets = concat([local.loopback, local.pod], local.tailnet, local.mesh) },
    { name = "trustd", ports = [50001], protocol = "tcp", subnets = concat([local.loopback], local.tailnet, local.mesh) },
    { name = "kubernetes-api", ports = [6443], protocol = "tcp", subnets = concat([local.loopback, local.pod, var.service_network_cidr], local.tailnet, local.mesh) },
    { name = "kubelet", ports = [10250], protocol = "tcp", subnets = length(local.mesh) == 0 ? concat([local.loopback, local.pod], local.tailnet) : concat([local.loopback], var.node_cidrs.controlplane) },
    { name = "etcd", ports = ["2379-2380"], protocol = "tcp", subnets = concat([local.loopback], var.node_cidrs.controlplane) },
    { name = "cilium-vxlan", ports = [8472], protocol = "udp", subnets = concat([local.loopback], local.mesh) },
    { name = "cilium-health", ports = [4240], protocol = "tcp", subnets = concat([local.loopback, local.pod], local.mesh) },
    { name = "hubble-peer", ports = [4244], protocol = "tcp", subnets = concat([local.loopback, local.pod], local.mesh) },
    { name = "hubble-relay", ports = [4245], protocol = "tcp", subnets = concat([local.loopback, local.pod], local.tailnet, local.mesh) },
  ]
  fabric_rules = concat(
    var.fabric == "tailscale" ? [{
      name = "tailscale-direct", ports = ["41641"], protocol = "udp", subnets = ["0.0.0.0/0", "::/0"], roles = ["controlplane", "worker"]
    }] : [],
    var.fabric == "kubespan" && length(local.mesh) > 0 ? [{
      name = "kubespan", ports = ["51820"], protocol = "udp", subnets = local.mesh, roles = ["controlplane", "worker"]
    }] : [],
    var.firewall_extra_rules,
  )

  firewall_patches = { for role in ["controlplane", "worker"] : role => var.enable_firewall ? concat(
    [yamlencode({ apiVersion = "v1alpha1", kind = "NetworkDefaultActionConfig", ingress = "block" })],
    [for rule in local.base_rules : yamlencode({
      apiVersion   = "v1alpha1", kind = "NetworkRuleConfig", name = rule.name,
      portSelector = { ports = rule.ports, protocol = rule.protocol },
      ingress      = [for subnet in distinct(rule.subnets) : { subnet = subnet }]
    }) if role == "controlplane" || !contains(["etcd", "kubernetes-api", "trustd"], rule.name)],
    [for rule in local.fabric_rules : yamlencode({
      apiVersion   = "v1alpha1", kind = "NetworkRuleConfig", name = rule.name,
      portSelector = { ports = rule.ports, protocol = rule.protocol },
      ingress      = [for subnet in distinct(rule.subnets) : { subnet = subnet }]
    }) if contains(rule.roles, role)],
  ) : [] }
}
