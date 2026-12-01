# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

mock_provider "openstack" {}
variables {
  cluster_name           = "contract"
  nodes                  = { a = { hostname = "test-a", role = "controlplane", node_class = "vm" }, b = { hostname = "test-b", role = "worker", node_class = "vm" } }
  image_urls             = { vm = "https://factory.talos.dev/image/376567988ad370138ad8b2698212367b8edcb69b5fd68c80be1f2ec7d603b4ba/v1.13.5/openstack-amd64.raw.xz" }
  identity_ready         = { a = "", b = "" }
  machine_configurations = { a = "config-a", b = "config-b" }
  fabric                 = "tailscale"
}

run "encrypted_public_underlay" {
  command = plan

  module {
    source = "./modules/node-ovh-publiccloud"
  }
  assert {
    condition     = length(openstack_networking_secgroup_rule_v2.mesh) == 0 && openstack_networking_secgroup_rule_v2.encrypted_mesh["IPv4"].port_range_min == 41641
    error_message = "Expose only the configured encrypted fabric on Ext-Net."
  }
  assert {
    condition     = length(openstack_compute_instance_v2.node) == 2 && endswith(openstack_images_image_v2.talos["vm"].image_source_url, "/openstack-amd64.qcow2")
    error_message = "Both roles must boot from the same class image."
  }
}

run "private_underlay" {
  command = plan

  module {
    source = "./modules/node-ovh-publiccloud"
  }
  variables {
    fabric               = "private"
    private_network_cidr = "172.20.1.0/24"
    zone                 = "ovh-gra"
  }
  assert {
    condition     = alltrue([for k in ["a", "b"] : output.topology_labels[k]["topology.kubernetes.io/zone"] == "ovh-gra"])
    error_message = "Every node in a regional adapter must expose the same configured provider-qualified zone."
  }
  assert {
    condition     = length(openstack_networking_secgroup_rule_v2.encrypted_mesh) == 0 && length(openstack_networking_port_v2.private) == 2 && openstack_networking_secgroup_rule_v2.mesh["etcd"].port_range_max == 2380
    error_message = "Private peers require per-node ports and a restricted etcd rule."
  }
}

run "kubespan_underlay" {
  command = plan
  module { source = "./modules/node-ovh-publiccloud" }
  variables { fabric = "kubespan" }
  override_resource {
    target = openstack_networking_secgroup_v2.public
    values = { id = "00000000-0000-4000-8000-000000000001" }
  }
  assert {
    condition = toset(keys(openstack_networking_secgroup_rule_v2.encrypted_mesh)) == toset(["IPv4", "IPv6"]) && alltrue([
      for family, rule in openstack_networking_secgroup_rule_v2.encrypted_mesh :
      rule.ethertype == family && rule.direction == "ingress" && rule.protocol == "udp" &&
      rule.port_range_min == 51820 && rule.port_range_max == 51820 &&
      rule.remote_group_id == "00000000-0000-4000-8000-000000000001"
    ]) && length(openstack_networking_secgroup_rule_v2.mesh) == 0
    error_message = "KubeSpan must expose only UDP 51820 on the public underlay, restricted to member ports in both address families."
  }
}
