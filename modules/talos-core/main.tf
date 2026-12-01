# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

resource "talos_machine_secrets" "this" {}

resource "talos_image_factory_schematic" "class" {
  for_each = var.node_classes
  schematic = yamlencode({
    customization = {
      extraKernelArgs  = each.value.kernel_args
      systemExtensions = { officialExtensions = each.value.extensions }
    }
  })
}

data "talos_image_factory_urls" "class" {
  for_each      = var.node_classes
  talos_version = var.talos_version
  schematic_id  = talos_image_factory_schematic.class[each.key].id
  architecture  = each.value.architecture
  platform      = each.value.platform
}

locals {
  controlplanes = [for k, n in var.nodes : k if n.role == "controlplane"]
  tailnet_nodes = { for k, n in var.nodes : k => n if n.tailscale_hostname != "" }
  endpoint_host = trimsuffix(trimprefix(regex("^https://(.+):[0-9]+$", var.cluster_endpoint)[0], "["), "]")
  cp_fqdns      = [for k, n in local.tailnet_nodes : "${n.tailscale_hostname}.${var.tailscale_tailnet}.ts.net" if n.role == "controlplane"]
  cilium_settings = compact([
    var.cluster_id == null ? "" : "cluster.id=${var.cluster_id}",
    var.cilium_mtu != null ? "MTU=${var.cilium_mtu}" : var.fabric == "tailscale" ? "MTU=1230" : "",
    contains(["tailscale", "kubespan"], var.fabric) ? "bpf.masquerade=false" : "",
    contains(["tailscale", "kubespan"], var.fabric) ? "bpf.hostLegacyRouting=true" : "",
  ])
  manifests = concat(var.cilium_enabled ? [{
    name = "cilium-install"
    contents = templatefile("${path.module}/templates/cilium-install-job.yaml.tftpl", {
      cilium_version   = var.cilium_version
      cilium_cli_image = var.cilium_cli_image
      cilium_settings  = local.cilium_settings
    })
  }] : [], var.inline_manifests)
  network = merge({
    podSubnets     = [var.pod_network_cidr]
    serviceSubnets = [var.service_network_cidr]
  }, var.cilium_enabled ? { cni = { name = "none" } } : {})
  etcd = merge(
    length(var.etcd_extra_args) > 0 ? { extraArgs = var.etcd_extra_args } : {},
    length(var.etcd_advertised_subnets) > 0 ? { advertisedSubnets = var.etcd_advertised_subnets } : {},
    length(var.etcd_listen_subnets) > 0 ? { listenSubnets = var.etcd_listen_subnets } : {},
  )
  sans = { for k, n in var.nodes : k => distinct(concat([local.endpoint_host], local.cp_fqdns,
  n.tailscale_hostname != "" ? ["${n.tailscale_hostname}.${var.tailscale_tailnet}.ts.net"] : [], n.cert_sans)) }
}

data "talos_machine_configuration" "node" {
  for_each           = var.nodes
  cluster_name       = var.cluster_name
  cluster_endpoint   = var.cluster_endpoint
  machine_type       = each.value.role
  machine_secrets    = talos_machine_secrets.this.machine_secrets
  talos_version      = var.talos_version
  kubernetes_version = var.kubernetes_version
  config_patches = concat(compact([
    yamlencode({ apiVersion = "v1alpha1", kind = "HostnameConfig", auto = "off", hostname = each.value.hostname }),
    each.value.tailscale_hostname == "" ? "" : yamlencode({
      apiVersion = "v1alpha1", kind = "ExtensionServiceConfig", name = "tailscale",
      environment = concat([
        "TS_AUTHKEY=${tailscale_tailnet_key.node[each.key].key}",
        "TS_AUTH_ONCE=true", "TS_HOSTNAME=${each.value.tailscale_hostname}"
      ], var.tailscale_extra_args, var.tailscale_tun_mode || var.fabric == "tailscale" ? ["TS_USERSPACE=false"] : [])
    }),
    yamlencode({
      machine = merge(
        { certSANs = local.sans[each.key] },
        { for key, value in {
          network = merge(
            each.value.role == "controlplane" && each.value.tailscale_hostname != "" ? {
              extraHostEntries = [{ ip = "127.0.0.1", aliases = [local.endpoint_host] }]
            } : {},
            var.fabric == "kubespan" ? { kubespan = { enabled = true } } : {},
          )
        } : key => value if length(value) > 0 },
        length(each.value.topology_labels) > 0 ? { nodeLabels = each.value.topology_labels } : {},
        length(var.kubelet_node_ip_valid_subnets) > 0 ? { kubelet = { nodeIP = { validSubnets = var.kubelet_node_ip_valid_subnets } } } : {},
      )
      cluster = merge(
        { network = local.network },
        var.cilium_enabled ? { proxy = { disabled = true } } : {},
        { for key, value in {
          apiServer                      = { certSANs = local.sans[each.key] }
          allowSchedulingOnControlPlanes = var.allow_scheduling_on_control_planes
          inlineManifests                = local.manifests
        } : key => value if each.value.role == "controlplane" },
        each.value.role == "controlplane" && length(local.etcd) > 0 ? { etcd = local.etcd } : {},
      )
    }),
  ]), each.value.config_patches, local.firewall_patches[each.value.role])

  lifecycle {
    precondition {
      condition     = contains(keys(var.node_classes), each.value.node_class)
      error_message = "Each node_class must name a configured Image Factory class."
    }
    precondition {
      condition     = !var.enable_firewall || each.value.lookup_tailnet_ip || contains(keys(var.api_addresses), each.key)
      error_message = "A firewalled node needs a discovered Tailscale address or an explicit private API address."
    }
    precondition {
      condition     = each.value.tailscale_hostname == "" ? !var.enable_firewall && var.fabric != "tailscale" : var.tailscale_tailnet != "" && contains(var.node_classes[each.value.node_class].extensions, "siderolabs/tailscale")
      error_message = "Firewall and Tailscale fabric require per-node Tailscale hostnames, a tailnet and the Tailscale extension."
    }
  }
}

locals {
  endpoints = { for k, n in var.nodes : k => lookup(var.api_addresses, k,
    n.tailscale_hostname != "" && n.lookup_tailnet_ip ? data.tailscale_device.node[k].addresses[0] : var.public_ips[k]
  ) }
}

resource "talos_machine_bootstrap" "seed" {
  client_configuration = talos_machine_secrets.this.client_configuration
  node                 = local.endpoints[var.bootstrap_node]
  endpoint             = local.endpoints[var.bootstrap_node]

  lifecycle {
    # etcd genesis happens once. The seed can acquire another address on a
    # later reinstall. Replacing a node must never schedule a second genesis.
    ignore_changes = [node, endpoint]
    precondition {
      condition     = length(var.provisioned_handles[var.bootstrap_node]) > 0
      error_message = "The bootstrap adapter must complete machine configuration injection first."
    }
    precondition {
      condition     = contains(local.controlplanes, var.bootstrap_node)
      error_message = "bootstrap_node must select an existing control-plane node."
    }
  }
}

resource "talos_machine_configuration_apply" "node" {
  for_each                    = var.nodes
  client_configuration        = talos_machine_secrets.this.client_configuration
  node                        = local.endpoints[each.key]
  endpoint                    = local.endpoints[each.key]
  machine_configuration_input = data.talos_machine_configuration.node[each.key].machine_configuration
  lifecycle {
    precondition {
      condition     = length(var.provisioned_handles[each.key]) > 0
      error_message = "Wait for node provisioning before live configuration apply."
    }
  }
  apply_mode = "auto"
  depends_on = [talos_machine_bootstrap.seed, terraform_data.upgrade]
}

resource "talos_cluster_kubeconfig" "this" {
  client_configuration = talos_machine_secrets.this.client_configuration
  node                 = local.endpoints[var.bootstrap_node]
  endpoint             = local.endpoints[var.bootstrap_node]
  depends_on           = [talos_machine_bootstrap.seed]
}

data "talos_client_configuration" "this" {
  cluster_name         = var.cluster_name
  client_configuration = talos_machine_secrets.this.client_configuration
  endpoints            = length(var.client_endpoints) > 0 ? var.client_endpoints : [for k in local.controlplanes : local.endpoints[k]]
  nodes                = length(var.client_nodes) > 0 ? var.client_nodes : values(local.endpoints)
}

data "talos_cluster_health" "this" {
  count                  = var.verify_talos_health ? 1 : 0
  client_configuration   = talos_machine_secrets.this.client_configuration
  endpoints              = length(var.client_endpoints) > 0 ? var.client_endpoints : [for k in local.controlplanes : local.endpoints[k]]
  control_plane_nodes    = [for k in local.controlplanes : local.endpoints[k]]
  worker_nodes           = [for k, n in var.nodes : local.endpoints[k] if n.role == "worker"]
  skip_kubernetes_checks = true
  depends_on             = [talos_machine_bootstrap.seed]
}
