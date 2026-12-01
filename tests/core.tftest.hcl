# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

mock_provider "talos" {}
mock_provider "tailscale" {
  mock_data "tailscale_device" {
    defaults = { addresses = ["100.64.0.5"] }
  }
}

variables {
  cluster_name     = "example"
  cluster_endpoint = "https://api.example.test:6443"
  bootstrap_node   = "cp"
  talos_version    = "v1.13.5"
  nodes = {
    cp     = { hostname = "example-cp", role = "controlplane", node_class = "vm" }
    worker = { hostname = "example-worker", role = "worker", node_class = "vm" }
  }
  public_ips          = { cp = "192.0.2.1", worker = "192.0.2.2" }
  provisioned_handles = { cp = "ready-cp", worker = "ready-worker" }
  replace_trigger_ids = { cp = "gen-cp", worker = "gen-worker" }
}

run "default_roles" {
  command = plan
  module { source = "./modules/talos-core" }
  assert {
    condition     = data.talos_machine_configuration.node["worker"].machine_type == "worker" && !can(yamldecode(data.talos_machine_configuration.node["worker"].config_patches[1]).cluster.inlineManifests)
    error_message = "Workers must omit the control-plane manifests."
  }
  assert {
    condition     = !can(yamldecode(data.talos_machine_configuration.node["cp"].config_patches[1]).cluster.etcd) && !can(yamldecode(data.talos_machine_configuration.node["cp"].config_patches[1]).machine.kubelet.nodeIP)
    error_message = "Default rendering must omit etcd and kubelet pinning."
  }
  assert {
    condition     = alltrue([for setting in local.cilium_settings : !startswith(setting, "MTU=")])
    error_message = "Only an explicit MTU or the Tailscale fabric selects a link size."
  }
}

run "tailnet_mesh" {
  command = plan
  module { source = "./modules/talos-core" }
  variables {
    nodes = {
      cp     = { hostname = "example-cp", tailscale_hostname = "example-cp", role = "controlplane", node_class = "vm" }
      worker = { hostname = "example-worker", tailscale_hostname = "example-worker", role = "worker", node_class = "vm" }
    }
    tailscale_tailnet             = "example"
    enable_firewall               = true
    fabric                        = "tailscale"
    node_cidrs                    = { controlplane = ["100.64.0.1/32"], worker = ["100.64.0.2/32"] }
    etcd_advertised_subnets       = ["100.64.0.0/10"]
    etcd_listen_subnets           = ["100.64.0.0/10"]
    etcd_extra_args               = { "heartbeat-interval" = "150", "election-timeout" = "1500" }
    kubelet_node_ip_valid_subnets = ["100.64.0.0/10"]
    cluster_id                    = 42
  }
  assert {
    condition     = !anytrue([for p in local.firewall_patches["worker"] : try(yamldecode(p).name == "etcd", false)]) && [for p in local.firewall_patches["controlplane"] : yamldecode(p).ingress if try(yamldecode(p).name == "etcd", false)][0][1].subnet == "100.64.0.1/32"
    error_message = "Etcd mesh ingress must be limited to control-plane source prefixes and destinations."
  }
  assert {
    condition     = alltrue([for flag in ["MTU=1280", "bpf.hostLegacyRouting=true", "bpf.masquerade=false", "cluster.id=42"] : strcontains(local.manifests[0].contents, "--set ${flag}")])
    error_message = "The opt-in Tailscale fabric must set the Cilium MTU, cluster ID and host routing profile."
  }
  assert {
    condition     = local.etcd.advertisedSubnets == tolist(var.etcd_advertised_subnets) && local.etcd.listenSubnets == tolist(var.etcd_listen_subnets) && local.etcd.extraArgs == tomap(var.etcd_extra_args)
    error_message = "Every control plane must consume the same etcd pinning and timing settings."
  }
}

run "override_fabric_link_mtu" {
  command = plan
  module { source = "./modules/talos-core" }
  variables {
    nodes = {
      cp = { hostname = "example-cp", tailscale_hostname = "example-cp", role = "controlplane", node_class = "vm" }
    }
    tailscale_tailnet = "example"
    fabric            = "tailscale"
    cilium_mtu        = 1360
  }
  assert {
    condition     = contains(local.cilium_settings, "MTU=1360") && !contains(local.cilium_settings, "MTU=1280")
    error_message = "An explicit link MTU must take precedence over the fabric default."
  }
}

run "reject_worker_seed" {
  command = plan
  module { source = "./modules/talos-core" }
  variables { bootstrap_node = "worker" }
  expect_failures = [talos_machine_bootstrap.seed]
}

run "render_control_plane_tuning" {
  command = plan
  module { source = "./modules/talos-core" }
  variables {
    pod_network_cidr              = "10.80.0.0/16"
    service_network_cidr          = "10.81.0.0/16"
    etcd_advertised_subnets       = ["192.0.2.0/24"]
    etcd_listen_subnets           = ["192.0.2.0/24"]
    etcd_extra_args               = { "heartbeat-interval" = "150", "election-timeout" = "1500" }
    kubelet_node_ip_valid_subnets = ["192.0.2.0/24"]
  }
  assert {
    condition = jsonencode(yamldecode(data.talos_machine_configuration.node["cp"].config_patches[1]).cluster.etcd) == jsonencode({
      advertisedSubnets = ["192.0.2.0/24"], listenSubnets = ["192.0.2.0/24"],
      extraArgs         = { "heartbeat-interval" = "150", "election-timeout" = "1500" }
    }) && !can(yamldecode(data.talos_machine_configuration.node["worker"].config_patches[1]).cluster.etcd)
    error_message = "The generated etcd settings must apply only to control planes."
  }
  assert {
    condition = alltrue([for k in ["cp", "worker"] :
      yamldecode(data.talos_machine_configuration.node[k].config_patches[1]).machine.kubelet.nodeIP.validSubnets[0] == "192.0.2.0/24" &&
      yamldecode(data.talos_machine_configuration.node[k].config_patches[1]).cluster.network.podSubnets[0] == "10.80.0.0/16" &&
      yamldecode(data.talos_machine_configuration.node[k].config_patches[1]).cluster.network.serviceSubnets[0] == "10.81.0.0/16"
    ])
    error_message = "Worker and control-plane configs must render the same subnet pins and cluster CIDRs."
  }
}

run "reject_out_of_range_cluster_id" {
  command = plan
  module { source = "./modules/talos-core" }
  variables { cluster_id = 256 }
  expect_failures = [var.cluster_id]
}

run "kubespan_fabric" {
  command = plan
  module { source = "./modules/talos-core" }
  variables {
    fabric = "kubespan"
  }
  assert {
    condition = alltrue([for k in ["cp", "worker"] :
      yamldecode(data.talos_machine_configuration.node[k].config_patches[1]).machine.network.kubespan.enabled
    ])
    error_message = "Selecting KubeSpan must enable it in the machine network patch on both node roles."
  }
}

run "kubespan_with_management_tailnet" {
  command = plan
  module { source = "./modules/talos-core" }
  variables {
    nodes = {
      cp     = { hostname = "example-cp", tailscale_hostname = "example-cp", role = "controlplane", node_class = "vm" }
      worker = { hostname = "example-worker", tailscale_hostname = "example-worker", role = "worker", node_class = "vm" }
    }
    tailscale_tailnet = "example"
    enable_firewall   = true
    fabric            = "kubespan"
    node_cidrs        = { controlplane = ["192.0.2.1/32"], worker = ["192.0.2.2/32"] }
  }
  assert {
    condition = alltrue([for role in ["controlplane", "worker"] : [
      for rule in [for patch in local.firewall_patches[role] : yamldecode(patch)] : (
        rule.name == "kubespan" && rule.portSelector.ports == ["51820"] &&
        toset([for source in rule.ingress : source.subnet]) == toset(concat(var.node_cidrs.controlplane, var.node_cidrs.worker))
      ) if try(rule.portSelector.protocol == "udp" && rule.name != "cilium-vxlan", false)
    ] == [true]])
    error_message = "The KubeSpan tunnel must allow only UDP 51820 from configured peers on each role, including when a management tailnet is present."
  }
}
