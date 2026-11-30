# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

mock_provider "openstack" {}
mock_provider "talos" {
  mock_data "talos_image_factory_urls" {
    defaults = {
      urls = { disk_image = "https://factory.talos.dev/image/376567988ad370138ad8b2698212367b8edcb69b5fd68c80be1f2ec7d603b4ba/v1.13.5/openstack-amd64.raw.xz" }
    }
  }
}
mock_provider "tailscale" {}

run "compose_three_nodes" {
  command = plan
  module {
    source = "./fixtures/publiccloud"
  }
  variables {
    fixture_name      = "e2e-test"
    tailnet_dns_label = "test"
    controlplanes     = 3
  }
  assert {
    condition     = length(output.instance_ids) == 3
    error_message = "The composed adapter must expose each Nova installation handle."
  }
}
