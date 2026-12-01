# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

mock_provider "talos" {}
mock_provider "tailscale" {}

run "compose_core_with_adapter_handles" {
  command = plan
  variables {
    cluster_name        = "example"
    cluster_endpoint    = "https://api.example.test:6443"
    talos_version       = "v1.13.5"
    bootstrap_node      = "seed"
    nodes               = { seed = { hostname = "example", role = "controlplane", node_class = "vm" } }
    public_ips          = { seed = "192.0.2.1" }
    provisioned_handles = { seed = "ready" }
    replace_trigger_ids = { seed = "gen" }
  }
  assert {
    condition     = contains(keys(output.machine_configurations), "seed") && contains(keys(output.image_urls), "vm") && output.identity_ready["seed"] == ""
    error_message = "The public entry point must expose the core config, image URL and identity contract back to the adapter."
  }
}
