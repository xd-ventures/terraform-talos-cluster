# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

mock_provider "ovh" {}

variables {
  ovh_subsidiary        = "FR"
  hostname              = "storage-a"
  disk_image            = "https://factory.talos.dev/image/example/v1.13.5/openstack-amd64.raw.xz"
  machine_configuration = "version: v1alpha1\n"
}

run "byoi" {
  command = plan
  module {
    source = "./modules/node-ovh-baremetal"
  }
  assert {
    condition     = ovh_dedicated_server_reinstall_task.this.customizations[0].image_url == "https://factory.talos.dev/image/example/v1.13.5/openstack-amd64.qcow2"
    error_message = "The default BYOI format must reference the qcow2 image."
  }
  assert {
    condition     = ovh_dedicated_server_reinstall_task.this.customizations[0].config_drive_user_data == base64encode(var.machine_configuration)
    error_message = "OVH must receive base64 user data."
  }
  assert {
    condition     = length(output.topology_labels) == 0
    error_message = "Zone labels are opt-in for existing installations."
  }
}

run "upgrade" {
  command = plan
  module {
    source = "./modules/node-ovh-baremetal"
  }
  variables {
    upgrade_mode = "upgrade"
    zone         = "ovh-gra"
  }
  assert {
    condition     = terraform_data.reinstall.triggers_replace == { hostname = "storage-a", generation = "1", image_type = "qcow2", image = "in-place-upgrade" }
    error_message = "A staged image upgrade must preserve the node's reinstall trigger."
  }
  assert {
    condition     = output.topology_labels["topology.kubernetes.io/zone"] == "ovh-gra"
    error_message = "The selected provider site must reach the node contract."
  }
}

run "adopt_single_node_tuple" {
  command = plan
  module { source = "./modules/node-ovh-baremetal" }
  variables {
    adopted_reinstall_trigger = ["image", "qcow2", "example", "v1.13.5", "endpoint", "extensions", "sans", "host", "tailnet", "args", true, "pods", "services", "v4", "v6", "zfs", "ephemeral", "hosts", false]
  }
  assert {
    condition     = jsonencode(terraform_data.reinstall.triggers_replace) == jsonencode(var.adopted_reinstall_trigger)
    error_message = "Adoption must retain every field and type of the existing trigger."
  }
}
