# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

resource "openstack_networking_secgroup_v2" "public" {
  name = "${var.cluster_name}-underlay"
  tags = var.tags
}

resource "openstack_networking_secgroup_rule_v2" "encrypted_mesh" {
  for_each          = var.fabric == "private" ? toset([]) : toset(["IPv4", "IPv6"])
  security_group_id = openstack_networking_secgroup_v2.public.id
  direction         = "ingress"
  ethertype         = each.key
  protocol          = "udp"
  remote_group_id   = var.fabric == "kubespan" ? openstack_networking_secgroup_v2.public.id : null
  port_range_min    = var.fabric == "tailscale" ? 41641 : 51820
  port_range_max    = var.fabric == "tailscale" ? 41641 : 51820
}

resource "openstack_networking_secgroup_v2" "node" {
  count = length(openstack_networking_network_v2.private)
  name  = "${var.cluster_name}-private-members"
  tags  = var.tags
}

resource "openstack_networking_secgroup_v2" "cp" {
  count = length(openstack_networking_network_v2.private)
  name  = "${var.cluster_name}-private-controlplanes"
  tags  = var.tags
}

locals {
  private_rules = {
    # [destination group, source group, protocol, first port, last port]
    etcd       = ["cp", "cp", "tcp", 2379, 2380]
    kubernetes = ["cp", "node", "tcp", 6443, 6443]
    trustd     = ["node", "node", "tcp", 50001, 50001]
    talos      = ["node", "node", "tcp", 50000, 50000]
    kubelet    = ["node", "cp", "tcp", 10250, 10250]
    vxlan      = ["node", "node", "udp", 8472, 8472]
    health     = ["node", "node", "tcp", 4240, 4240]
    hubble     = ["node", "node", "tcp", 4244, 4245]
  }
}

resource "openstack_networking_secgroup_rule_v2" "mesh" {
  for_each          = var.fabric == "private" ? local.private_rules : {}
  security_group_id = each.value[0] == "cp" ? openstack_networking_secgroup_v2.cp[0].id : openstack_networking_secgroup_v2.node[0].id
  remote_group_id   = each.value[1] == "cp" ? openstack_networking_secgroup_v2.cp[0].id : openstack_networking_secgroup_v2.node[0].id
  direction         = "ingress"
  ethertype         = "IPv4"
  protocol          = each.value[2]
  port_range_min    = each.value[3]
  port_range_max    = each.value[4]
}
