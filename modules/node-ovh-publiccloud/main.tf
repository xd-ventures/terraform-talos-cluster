# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

resource "openstack_images_image_v2" "talos" {
  for_each         = var.image_urls
  name             = "${var.cluster_name}-${each.key}-${substr(sha256(each.value), 0, 12)}"
  image_source_url = replace(each.value, "/openstack-amd64\\.raw\\.(xz|zst)$/", "openstack-amd64.qcow2")
  container_format = "bare"
  disk_format      = "qcow2"
  visibility       = "private"
  tags             = var.tags
}

data "openstack_networking_network_v2" "external" {
  name     = var.external_network_name
  external = true
}

resource "openstack_networking_network_v2" "private" {
  count = var.private_network_cidr == null ? 0 : 1
  name  = "${var.cluster_name}-mesh"
  tags  = var.tags
}

resource "openstack_networking_subnet_v2" "private" {
  count       = length(openstack_networking_network_v2.private)
  name        = "${var.cluster_name}-mesh"
  network_id  = openstack_networking_network_v2.private[0].id
  cidr        = var.private_network_cidr
  ip_version  = 4
  no_gateway  = true
  enable_dhcp = true
  tags        = var.tags
}

resource "openstack_networking_port_v2" "public" {
  for_each           = var.nodes
  name               = "${var.cluster_name}-${each.key}-public"
  network_id         = data.openstack_networking_network_v2.external.id
  security_group_ids = [openstack_networking_secgroup_v2.public.id]
  tags               = var.tags
}

resource "openstack_networking_port_v2" "private" {
  for_each           = var.private_network_cidr == null ? {} : var.nodes
  name               = "${var.cluster_name}-${each.key}-private"
  network_id         = openstack_networking_network_v2.private[0].id
  security_group_ids = concat([openstack_networking_secgroup_v2.node[0].id], each.value.role == "controlplane" ? [openstack_networking_secgroup_v2.cp[0].id] : [])
  tags               = var.tags

  fixed_ip {
    subnet_id = openstack_networking_subnet_v2.private[0].id
  }
}

# Generation is available before Talos mints a single-use key. Hash inputs so
# plans cannot echo project identifiers. Nova IDs would form a dependency cycle.
resource "terraform_data" "generation" {
  for_each = var.nodes
  triggers_replace = sha256(jsonencode([
    each.value,
    openstack_images_image_v2.talos[each.value.node_class].id,
    openstack_networking_port_v2.public[each.key].id,
    try(openstack_networking_port_v2.private[each.key].id, null),
  ]))
}

# Keep the boot config for this generation. The Talos API applies ordinary
# config edits in place. A fresh generation captures a fresh join key and
# changes Nova user_data, which natively replaces that instance.
resource "terraform_data" "boot_config" {
  for_each = var.nodes
  input    = var.machine_configurations[each.key]
  triggers_replace = [
    terraform_data.generation[each.key].id,
    var.identity_ready[each.key],
  ]
  lifecycle {
    ignore_changes = [input]
  }
}

resource "openstack_compute_instance_v2" "node" {
  for_each    = var.nodes
  name        = each.value.hostname
  flavor_name = each.value.flavor
  image_id    = openstack_images_image_v2.talos[each.value.node_class].id
  user_data   = terraform_data.boot_config[each.key].output
  tags        = var.tags

  network {
    port = openstack_networking_port_v2.public[each.key].id
  }

  dynamic "network" {
    for_each = var.private_network_cidr == null ? [] : [openstack_networking_port_v2.private[each.key].id]
    content {
      port = network.value
    }
  }

  lifecycle {
    replace_triggered_by = [terraform_data.generation[each.key]]
    precondition {
      condition     = var.fabric != "private" || var.private_network_cidr != null
      error_message = "The private fabric needs a private subnet."
    }
    precondition {
      condition     = length(base64encode(terraform_data.boot_config[each.key].output)) <= 87380
      error_message = "Nova user_data exceeds the 65535-byte limit."
    }
  }
}
