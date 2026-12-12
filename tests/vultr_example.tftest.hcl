# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

mock_provider "vultr" {}
mock_provider "talos" {}
# Leave Tailscale unmocked to catch accidental requests for tailnet credentials.

run "single_node_firewall_and_composition" {
  command = plan
  module { source = "./examples/single-node-vultr" }
  variables { operator_ipv4 = "198.51.100.9" }
  override_resource {
    target = module.node.vultr_reserved_ip.node
    values = { subnet = "192.0.2.10" }
  }
  assert {
    condition = output.public_ip == "192.0.2.10" && toset(keys(vultr_firewall_rule.management)) == toset(["6443", "50000"]) && alltrue([
      for port, rule in vultr_firewall_rule.management :
      rule.port == port && rule.protocol == "tcp" && rule.ip_type == "v4" && rule.subnet == var.operator_ipv4 && rule.subnet_size == 32
    ])
    error_message = "Only the operator's single IPv4 may reach Talos and Kubernetes management ports."
  }
}

run "import_iso_from_direct_host" {
  command = plan
  module { source = "./examples/single-node-vultr" }
  variables { operator_ipv4 = "198.51.100.9" }
  plan_options {
    # The full example is planned above. This assertion needs only the ISO URL.
    target = [vultr_iso_private.talos]
  }

  override_module {
    target = module.cluster.module.core
    outputs = {
      installation_media = { vultr = {
        iso_url         = "https://factory.talos.dev/image/example/v1.13.5/vultr-amd64.iso"
        installer_image = "factory.talos.dev/vultr-installer/example:v1.13.5"
      } }
    }
  }
  assert {
    condition     = vultr_iso_private.talos.url == "https://pxe.factory.talos.dev/image/example/v1.13.5/vultr-amd64.iso"
    error_message = "Vultr must receive the direct HTTPS URL for the native installation ISO."
  }
}

run "reject_management_cidr" {
  command = plan
  module { source = "./examples/single-node-vultr" }
  variables { operator_ipv4 = "0.0.0.0/0" }
  expect_failures = [var.operator_ipv4]
}
