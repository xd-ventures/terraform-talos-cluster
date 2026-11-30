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
    condition     = terraform_data.reinstall.triggers_replace == ["storage-a", "1", "qcow2", "in-place-upgrade"]
    error_message = "A staged image upgrade must preserve the node's reinstall trigger."
  }
  assert {
    condition     = output.topology_labels["topology.kubernetes.io/zone"] == "ovh-gra"
    error_message = "The selected provider site must reach the node contract."
  }
}
