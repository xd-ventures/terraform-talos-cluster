# terraform-talos-cluster

> Provider-agnostic Talos Linux Kubernetes clusters — an OpenTofu module with
> pluggable node adapters (OVH dedicated servers, OVH Public Cloud).

The persistent consumer runs the signed `v0.1.1` release. Use the following Git source for the root module. The tagged README gives the input and output tables for that exact release. [Release notes](https://github.com/xd-ventures/terraform-talos-cluster/releases/tag/v0.1.1) · [Tagged module reference](https://github.com/xd-ventures/terraform-talos-cluster/blob/v0.1.1/README.md#inputs)

```hcl
source = "git::https://github.com/xd-ventures/terraform-talos-cluster.git?ref=v0.1.1"
```

The planned OpenTofu Registry address is `xd-ventures/cluster/talos`. Publication awaits the v1.0 release gates. Terraform support for the Git source is best-effort. [Registry release criteria](https://github.com/xd-ventures/tf-xd-venture-talos01/issues/338)

> **Provenance**: extracted from
> [xd-ventures/tf-xd-venture-talos01](https://github.com/xd-ventures/tf-xd-venture-talos01)
> (ADR-0016), where it runs a production single-node cluster on an OVH
> dedicated server. Prior-art modules
> ([hcloud-talos](https://github.com/hcloud-talos/terraform-hcloud-talos),
> [hcloud-k8s](https://github.com/hcloud-k8s/terraform-hcloud-kubernetes),
> [sergelogvinov/terraform-talos](https://github.com/sergelogvinov/terraform-talos))
> were surveyed for design, not copied.

## Status

The root exposes the provider-independent cluster interface. Choose an adapter for each infrastructure provider. Version 0.x covers contract development and the consumer cutover. The v1.0 release and registry publication require verified end-to-end runs of the Tier 1 examples.

## Layout

```
.                        # provider-independent root module
├── modules/
│   ├── talos-core/            # provider-agnostic: secrets, machine configs, bootstrap,
│   │                          # Cilium, Tailscale identity, role-aware firewall
│   ├── node-ovh-baremetal/    # OVH dedicated server adapter (BYOI machinery)
│   └── node-ovh-publiccloud/  # OVH Public Cloud adapter (OpenStack)
├── examples/
│   ├── single-node-baremetal/ # the production-shaped configuration
│   ├── single-node-publiccloud/ # single control plane on an hourly VM
│   └── ha-3cp-publiccloud/    # 3 control planes on hourly-billable VMs
└── tests/                     # plan-only / mocked tofu test
```

Node adapters supply the core with a node's IP, provisioning handle and replacement trigger. The persistent consumer pins its two submodules to the same signed tag. Update the two references together and review their plan in the consumer repository. [Deployed wrapper](https://github.com/xd-ventures/tf-xd-venture-talos01/blob/4abd6f7/modules/talos-cluster/main.tf) · [Consumer release update](https://github.com/xd-ventures/tf-xd-venture-talos01/pull/527)

| Module block | `source` |
| --- | --- |
| Talos core | `git::https://github.com/xd-ventures/terraform-talos-cluster.git//modules/talos-core?ref=v0.1.1` |
| OVH bare-metal adapter | `git::https://github.com/xd-ventures/terraform-talos-cluster.git//modules/node-ovh-baremetal?ref=v0.1.1` |

## Support tiers (summary)

- **Tier 1 targets** are the single-node and three-control-plane OVH Public Cloud examples. A configuration earns end-to-end coverage when its protected, cost-bounded fixture run passes. [Fixture workflows and gates](TESTING.md)
- **Tier 2** includes the single-node bare-metal example and flag-gated alternatives. The dedicated-server adapter receives validation, mocked contract tests and periodic manual hardware checks. [Support policy](SUPPORT.md)

Contributors can propose another Tier 1 configuration with a working example, assertions and cost-bounded teardown. [Contribution guide](CONTRIBUTING.md)

## Cross-provider deployment costs

Estimate the monthly outbound bytes per source billing pool before choosing replica placement. Include storage rebuilds, etcd replication, registry pulls and observability exports. Compare node savings with projected overage and alert when usage reaches 80% of the included allowance or when the seven-day rate projects exhaustion before reset. For uncapped plans, compare projected spend with the compute saving. The consumer maintains the provider references, measurement protocol and worked example. [Cross-provider cost model](https://github.com/xd-ventures/tf-xd-venture-talos01/blob/main/docs/guides/CROSS_PROVIDER_NETWORK.md)

## Usage

The root composes `talos-core` with adapter inputs from your configuration. Pass stable node keys, a stable API endpoint and a seed control-plane key. Feed each adapter the rendered configuration and image URL, then return its completion handle and address to the root. Keep provider configuration and state in the caller.

The dedicated-server example shows the complete graph, including import of the existing server. A Public Cloud fixture uses the same core interface with the OpenStack adapter. [Dedicated-server example](examples/single-node-baremetal/) · [Public Cloud example](examples/ha-3cp-publiccloud/)

Choose a fabric explicitly. Tailscale enables TUN mode and Cilium's MTU and host-routing settings. KubeSpan and provider-private networking are opt-in alternatives. Reserve nonoverlapping CIDRs for independent clusters. The proposed persistent fabric awaits deployment-shaped benchmark results. [Core networking inputs and firewall matrix](modules/talos-core/README.md)

<!-- BEGIN_TF_DOCS -->
## Requirements

| Name | Version |
|------|---------|
| <a name="requirement_terraform"></a> [terraform](#requirement\_terraform) | >= 1.6.0 |
| <a name="requirement_tailscale"></a> [tailscale](#requirement\_tailscale) | >= 0.29.0, < 1.0 |
| <a name="requirement_talos"></a> [talos](#requirement\_talos) | ~> 0.12.0 |

## Providers

No providers.

## Modules

| Name | Source | Version |
|------|--------|---------|
| <a name="module_core"></a> [core](#module\_core) | ./modules/talos-core | n/a |

## Resources

No resources.

## Inputs

| Name | Description | Type | Default | Required |
|------|-------------|------|---------|:--------:|
| <a name="input_bootstrap_node"></a> [bootstrap\_node](#input\_bootstrap\_node) | Key of the seed control plane for the first etcd bootstrap. | `string` | n/a | yes |
| <a name="input_cluster_endpoint"></a> [cluster\_endpoint](#input\_cluster\_endpoint) | Stable Kubernetes API URL selected before provisioning, shared by every node. | `string` | n/a | yes |
| <a name="input_cluster_name"></a> [cluster\_name](#input\_cluster\_name) | Name of the Kubernetes cluster | `string` | n/a | yes |
| <a name="input_nodes"></a> [nodes](#input\_nodes) | Node inventory keyed by stable identity. Config patches apply before firewall documents. Supply stable pre-install values only. | <pre>map(object({<br/>    hostname           = string<br/>    role               = string<br/>    node_class         = string<br/>    tailscale_hostname = optional(string, "")<br/>    topology_labels    = optional(map(string), {})<br/>    config_patches     = optional(list(string), [])<br/>    cert_sans          = optional(list(string), [])<br/>    lookup_tailnet_ip  = optional(bool, true)<br/>  }))</pre> | n/a | yes |
| <a name="input_provisioned_handles"></a> [provisioned\_handles](#input\_provisioned\_handles) | Adapter completion ID for each node. Referenced only by post-install operations. | `map(string)` | n/a | yes |
| <a name="input_public_ips"></a> [public\_ips](#input\_public\_ips) | Address of each provisioned node used without tailnet lookup. | `map(string)` | n/a | yes |
| <a name="input_replace_trigger_ids"></a> [replace\_trigger\_ids](#input\_replace\_trigger\_ids) | Per-node fresh-install generation from each adapter. Must be available before config injection. | `map(string)` | n/a | yes |
| <a name="input_talos_version"></a> [talos\_version](#input\_talos\_version) | Talos OS version to deploy (e.g., v1.12.0) | `string` | n/a | yes |
| <a name="input_allow_scheduling_on_control_planes"></a> [allow\_scheduling\_on\_control\_planes](#input\_allow\_scheduling\_on\_control\_planes) | Permit application pods to run on control-plane nodes. | `bool` | `true` | no |
| <a name="input_api_addresses"></a> [api\_addresses](#input\_api\_addresses) | Optional per-node API transport overrides. Keys not present use their discovered tailnet or public address. | `map(string)` | `{}` | no |
| <a name="input_cilium_cli_image"></a> [cilium\_cli\_image](#input\_cilium\_cli\_image) | Bootstrap and cleanup Job image containing the Cilium CLI, shell and kubectl. Pin its multi-platform index as repo:tag@sha256:digest. | `string` | `"ghcr.io/xd-ventures/talos-cilium-installer:1@sha256:354258000ba613b46844ced1902833fcc0033cfdea320b3ca290d0ef8bcf196a"` | no |
| <a name="input_cilium_enabled"></a> [cilium\_enabled](#input\_cilium\_enabled) | Install Cilium through the control-plane inline manifests. | `bool` | `true` | no |
| <a name="input_cilium_mtu"></a> [cilium\_mtu](#input\_cilium\_mtu) | Underlying link MTU passed to Cilium. The Tailscale fabric defaults to 1280, yielding a 1230-byte IPv4 VXLAN Pod route. | `number` | `null` | no |
| <a name="input_cilium_version"></a> [cilium\_version](#input\_cilium\_version) | Cilium chart version installed (fresh bootstrap) or reconciled to (cilium upgrade on re-runs) by the install Job. Pinned so upgrades are deterministic instead of following the CLI's embedded default. | `string` | `"1.20.5"` | no |
| <a name="input_client_endpoints"></a> [client\_endpoints](#input\_client\_endpoints) | Optional explicit endpoints for the generated talosconfig. Defaults to all control-plane addresses. | `list(string)` | `[]` | no |
| <a name="input_client_nodes"></a> [client\_nodes](#input\_client\_nodes) | Optional explicit node targets in the generated talosconfig. Defaults to the inventory. | `list(string)` | `[]` | no |
| <a name="input_cluster_id"></a> [cluster\_id](#input\_cluster\_id) | Optional unique Cilium ClusterMesh cluster ID from 1 to 255. Requires distinct pod CIDRs. | `number` | `null` | no |
| <a name="input_enable_firewall"></a> [enable\_firewall](#input\_enable\_firewall) | Apply Talos ingress filtering from first boot. Management requires a reachable tailnet identity. | `bool` | `false` | no |
| <a name="input_etcd_advertised_subnets"></a> [etcd\_advertised\_subnets](#input\_etcd\_advertised\_subnets) | Pin etcd peer addresses before the first multi-node join. Changing pins requires a reboot. | `list(string)` | `[]` | no |
| <a name="input_etcd_extra_args"></a> [etcd\_extra\_args](#input\_etcd\_extra\_args) | Identical etcd timing and other args on every control-plane member. Reboot for changes to take effect. | `map(string)` | `{}` | no |
| <a name="input_etcd_listen_subnets"></a> [etcd\_listen\_subnets](#input\_etcd\_listen\_subnets) | Subnets on which etcd listens. Set before joining and reboot after changes. | `list(string)` | `[]` | no |
| <a name="input_fabric"></a> [fabric](#input\_fabric) | Optional fabric selection: tailscale, kubespan, or private. An empty value keeps single-node behavior. | `string` | `""` | no |
| <a name="input_firewall_extra_rules"></a> [firewall\_extra\_rules](#input\_firewall\_extra\_rules) | Additional ingress allows selected by destination role. | `list(object({ name = string, ports = list(string), protocol = string, subnets = list(string), roles = optional(set(string), ["controlplane", "worker"]) }))` | `[]` | no |
| <a name="input_inline_manifests"></a> [inline\_manifests](#input\_inline\_manifests) | Additional non-secret consumer manifests. Storage and backup configuration belongs to the consumer. | `list(object({ name = string, contents = string }))` | `[]` | no |
| <a name="input_kubelet_node_ip_valid_subnets"></a> [kubelet\_node\_ip\_valid\_subnets](#input\_kubelet\_node\_ip\_valid\_subnets) | Subnets used to select the kubelet node IP. Pin before the first multi-node join. | `list(string)` | `[]` | no |
| <a name="input_kubernetes_version"></a> [kubernetes\_version](#input\_kubernetes\_version) | Kubernetes version for the generated machine configuration (bare semver, e.g. 1.36.2). Must be within talos\_version's supported range. Changes apply in-place via talos\_machine\_configuration\_apply — no reinstall. | `string` | `"1.36.2"` | no |
| <a name="input_node_cidrs"></a> [node\_cidrs](#input\_node\_cidrs) | Trusted node mesh CIDRs by role. Prefer per-node prefixes. | `object({ controlplane = list(string), worker = list(string) })` | <pre>{<br/>  "controlplane": [],<br/>  "worker": []<br/>}</pre> | no |
| <a name="input_node_classes"></a> [node\_classes](#input\_node\_classes) | Talos Image Factory inputs by node class. Include siderolabs/tailscale in the class for nodes using tailnet identity. | <pre>map(object({<br/>    extensions   = list(string)<br/>    kernel_args  = optional(list(string), [])<br/>    architecture = optional(string, "amd64")<br/>    platform     = optional(string, "openstack")<br/>  }))</pre> | <pre>{<br/>  "baremetal": {<br/>    "extensions": [<br/>      "siderolabs/amd-ucode",<br/>      "siderolabs/zfs",<br/>      "siderolabs/tailscale"<br/>    ]<br/>  },<br/>  "vm": {<br/>    "extensions": [<br/>      "siderolabs/tailscale"<br/>    ]<br/>  }<br/>}</pre> | no |
| <a name="input_node_timeout_minutes"></a> [node\_timeout\_minutes](#input\_node\_timeout\_minutes) | Timeout for each staged upgrade and cluster recovery check. | `number` | `30` | no |
| <a name="input_pod_network_cidr"></a> [pod\_network\_cidr](#input\_pod\_network\_cidr) | Pod network CIDR — wired into both the cluster config (podSubnets) and the firewall rules so they cannot disagree (#244). Choose before provisioning. Changing cluster CIDRs requires a separate migration. | `string` | `"10.244.0.0/16"` | no |
| <a name="input_service_network_cidr"></a> [service\_network\_cidr](#input\_service\_network\_cidr) | Kubernetes service network CIDR (ClusterIP range) — wired into both the cluster config (serviceSubnets) and the firewall rules so they cannot disagree (#244). Choose before provisioning. Changing cluster CIDRs requires a separate migration. | `string` | `"10.96.0.0/12"` | no |
| <a name="input_tailscale_ephemeral"></a> [tailscale\_ephemeral](#input\_tailscale\_ephemeral) | Issue ephemeral single-use auth keys for disposable fixture nodes. Keep persistent nodes on durable identities. | `bool` | `false` | no |
| <a name="input_tailscale_extra_args"></a> [tailscale\_extra\_args](#input\_tailscale\_extra\_args) | Extra environment entries for the Tailscale extension in TS\_* KEY=VALUE form (e.g., ["TS\_ACCEPT\_ROUTES=true", "TS\_ADVERTISE\_EXIT\_NODE=true"]). These are ExtensionServiceConfig environment variables, NOT CLI flags — flag-style values would be silently ignored by the extension. | `list(string)` | `[]` | no |
| <a name="input_tailscale_ipv4_cidr"></a> [tailscale\_ipv4\_cidr](#input\_tailscale\_ipv4\_cidr) | Tailscale IPv4 CIDR range | `string` | `"100.64.0.0/10"` | no |
| <a name="input_tailscale_ipv6_cidr"></a> [tailscale\_ipv6\_cidr](#input\_tailscale\_ipv6\_cidr) | Tailscale IPv6 CIDR range | `string` | `"fd7a:115c:a1e0::/48"` | no |
| <a name="input_tailscale_tags"></a> [tailscale\_tags](#input\_tailscale\_tags) | Tags to apply to the Tailscale device via the generated auth key (e.g., ['tag:k8s-cluster']) | `list(string)` | <pre>[<br/>  "tag:k8s-cluster"<br/>]</pre> | no |
| <a name="input_tailscale_tailnet"></a> [tailscale\_tailnet](#input\_tailscale\_tailnet) | Tailnet name for ts.net DNS (e.g., 'tail1234' from hostname.tail1234.ts.net) | `string` | `""` | no |
| <a name="input_tailscale_tun_mode"></a> [tailscale\_tun\_mode](#input\_tailscale\_tun\_mode) | Enable host TUN mode on Tailscale nodes. Selecting the Tailscale fabric also enables this. | `bool` | `false` | no |
| <a name="input_upgrade_mode"></a> [upgrade\_mode](#input\_upgrade\_mode) | Use upgrade for staged Talos upgrades. In reinstall mode the adapter owns image changes. | `string` | `"reinstall"` | no |
| <a name="input_verify_talos_health"></a> [verify\_talos\_health](#input\_verify\_talos\_health) | Run a post-bootstrap Talos service health check over the resolved management endpoints. | `bool` | `false` | no |

## Outputs

| Name | Description |
|------|-------------|
| <a name="output_bootstrap_id"></a> [bootstrap\_id](#output\_bootstrap\_id) | Seed bootstrap resource ID. |
| <a name="output_devices"></a> [devices](#output\_devices) | Registered tailnet device IDs and addresses by node with lookups enabled. |
| <a name="output_identity_ready"></a> [identity\_ready](#output\_identity\_ready) | Cleanup completion handle by node for adapter config injection. |
| <a name="output_image_urls"></a> [image\_urls](#output\_image\_urls) | Class-keyed Image Factory disk URL for adapters. |
| <a name="output_kubeconfig"></a> [kubeconfig](#output\_kubeconfig) | Administrative Kubernetes configuration. |
| <a name="output_machine_configurations"></a> [machine\_configurations](#output\_machine\_configurations) | Rendered machine configurations by node, ready for adapter config injection. |
| <a name="output_schematic_ids"></a> [schematic\_ids](#output\_schematic\_ids) | Image Factory schematic IDs by class. |
| <a name="output_talos_health_checked"></a> [talos\_health\_checked](#output\_talos\_health\_checked) | True when the requested provider health check completed. |
| <a name="output_talosconfig"></a> [talosconfig](#output\_talosconfig) | Talos CLI client configuration with control-plane endpoint fan-out. |
<!-- END_TF_DOCS -->

## License

[Apache-2.0](LICENSE). Copyright Maciej Sawicki.
