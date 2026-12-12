# talos-core

Provider-agnostic Talos cluster core: machine secrets, per-role/per-node machine configs, bootstrap, Cilium, Tailscale identity, role-aware firewall. Node adapters feed it a uniform contract (node IPs, a provisioned handle, a per-node replace trigger) — new providers never change this module.

## Wiring a node

Choose a stable API endpoint and a seed control-plane key. A node class defines the platform, kernel arguments and extension order for its Image Factory schematic. Use the existing extension list in its existing order during migration. The staged upgrade driver checks the server version and schematic before changing a node. Compare the rendered machine configuration and planned state moves before consuming this module for an existing cluster.

1. Give the adapter the class's `image_urls` entry. Pass its new-install trigger to `replace_trigger_ids`.
2. Feed its `machine_configurations` entry and `identity_ready` handle back to the adapter for first-boot injection.
3. Return its IP and its **post-install** completion handle separately. Device lookup follows installation. etcd bootstrap runs only for initial genesis. A replacement node rejoins the existing cluster. Repairing a lost single-node etcd cluster requires the snapshot recovery procedure.
4. Keep consumer storage and backup jobs in `inline_manifests`. Use the node's `config_patches` for kernel modules, volume sizing and backup API permissions. Set the same storage label key on the node, pool Job and StorageClass. `topology_labels` can carry the site from an adapter into `machine.nodeLabels`.
5. Use `upgrade_mode = "upgrade"` in both the adapter and the core for in-place version changes. The apply runner needs Python 3, a compatible talosctl and `TALOSCONFIG`. A bounded worker batch upgrades first, followed by one control plane at a time with a full Talos health check after each batch and control plane. Multi-node control planes need an odd-sized quorum. Health failures abort the operation. A retry skips nodes already on the requested image.

The cluster endpoint is independent of node identity. Allocate its address or DNS name before provisioning. Additional stable control-plane addresses can be supplied through `cert_sans`. Machine configs, kubeconfig and talosconfig are sensitive outputs. Protect the backend and keep identifiers out of published plan logs.

## Fabric and addresses

Fabric selection is opt-in pending deployment measurements. [Benchmark criteria](../../scripts/benchmark/README.md) For the Tailscale fabric, pin etcd's advertised/listen subnets and kubelet's valid node subnets to the tailnet **before the first multi-node join**. The extension runs in TUN mode. For the default 1280-byte Tailscale TUN interface, the module passes `MTU=1280` to Cilium. Cilium subtracts 50 bytes for IPv4 VXLAN and installs a 1230-byte route in each Pod. An explicit `cilium_mtu` overrides the underlying link size. The fabric uses legacy host routing and disables BPF masquerade. Choose etcd heartbeat and election values from measured peer RTT and pass the same values to all members. Changes to etcd subnet pins and extra arguments take effect on reboot. For ClusterMesh, supply distinct pod CIDRs and a unique cluster ID per cluster.

With firewalling enabled the node needs its configured Tailscale identity at first boot. Ingress defaults to block. The following table lists additional mesh sources for configured node CIDRs. The single-node profile retains local API, pod, service and tailnet management access. Limit management reachability using tailnet ACLs.

| Destination | Protocol and ports | Mesh source |
| --- | --- | --- |
| Control plane etcd | TCP 2379–2380 | Control planes |
| Control plane Kubernetes API | TCP 6443 | All nodes |
| Talos API and trustd | TCP 50000, 50001 | All nodes |
| Kubelet | TCP 10250 | Control planes |
| Cilium VXLAN and health | UDP 8472, TCP 4240 | All nodes |
| Hubble peer and relay | TCP 4244, 4245 | All nodes |
| Tailscale fabric | UDP 41641 | IPv4 and IPv6 internet for direct WireGuard sessions |
| KubeSpan fabric | UDP 51820 | Configured node mesh |

Use `git::https://github.com/xd-ventures/terraform-talos-cluster.git//modules/talos-core?ref=v0.1.1` for the signed release. [Release and support status](../../README.md#use-a-release)

<!-- BEGIN_TF_DOCS -->
## Requirements

| Name | Version |
|------|---------|
| <a name="requirement_terraform"></a> [terraform](#requirement\_terraform) | >= 1.6.0 |
| <a name="requirement_tailscale"></a> [tailscale](#requirement\_tailscale) | >= 0.29.0, < 1.0 |
| <a name="requirement_talos"></a> [talos](#requirement\_talos) | ~> 0.12.0 |

## Providers

| Name | Version |
|------|---------|
| <a name="provider_tailscale"></a> [tailscale](#provider\_tailscale) | >= 0.29.0, < 1.0 |
| <a name="provider_talos"></a> [talos](#provider\_talos) | ~> 0.12.0 |
| <a name="provider_terraform"></a> [terraform](#provider\_terraform) | n/a |

## Modules

No modules.

## Resources

| Name | Type |
|------|------|
| [tailscale_tailnet_key.node](https://registry.terraform.io/providers/tailscale/tailscale/latest/docs/resources/tailnet_key) | resource |
| [talos_cluster_kubeconfig.this](https://registry.terraform.io/providers/siderolabs/talos/latest/docs/resources/cluster_kubeconfig) | resource |
| [talos_image_factory_schematic.class](https://registry.terraform.io/providers/siderolabs/talos/latest/docs/resources/image_factory_schematic) | resource |
| [talos_machine_bootstrap.seed](https://registry.terraform.io/providers/siderolabs/talos/latest/docs/resources/machine_bootstrap) | resource |
| [talos_machine_configuration_apply.node](https://registry.terraform.io/providers/siderolabs/talos/latest/docs/resources/machine_configuration_apply) | resource |
| [talos_machine_secrets.this](https://registry.terraform.io/providers/siderolabs/talos/latest/docs/resources/machine_secrets) | resource |
| [terraform_data.cleanup](https://registry.terraform.io/providers/hashicorp/terraform/latest/docs/resources/data) | resource |
| [terraform_data.upgrade](https://registry.terraform.io/providers/hashicorp/terraform/latest/docs/resources/data) | resource |
| [tailscale_device.node](https://registry.terraform.io/providers/tailscale/tailscale/latest/docs/data-sources/device) | data source |
| [talos_client_configuration.this](https://registry.terraform.io/providers/siderolabs/talos/latest/docs/data-sources/client_configuration) | data source |
| [talos_cluster_health.this](https://registry.terraform.io/providers/siderolabs/talos/latest/docs/data-sources/cluster_health) | data source |
| [talos_image_factory_urls.class](https://registry.terraform.io/providers/siderolabs/talos/latest/docs/data-sources/image_factory_urls) | data source |
| [talos_machine_configuration.node](https://registry.terraform.io/providers/siderolabs/talos/latest/docs/data-sources/machine_configuration) | data source |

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
| <a name="output_client_configuration"></a> [client\_configuration](#output\_client\_configuration) | Talos client credentials for adapters that install through the Talos API before bootstrap. |
| <a name="output_devices"></a> [devices](#output\_devices) | Registered tailnet device IDs and addresses by node with lookups enabled. |
| <a name="output_identity_ready"></a> [identity\_ready](#output\_identity\_ready) | Cleanup completion handle by node for adapter config injection. |
| <a name="output_image_urls"></a> [image\_urls](#output\_image\_urls) | Class-keyed Image Factory disk URL for adapters. |
| <a name="output_kubeconfig"></a> [kubeconfig](#output\_kubeconfig) | Administrative Kubernetes configuration. |
| <a name="output_machine_configurations"></a> [machine\_configurations](#output\_machine\_configurations) | Rendered machine configurations by node, ready for adapter config injection. |
| <a name="output_network_boot_assets"></a> [network\_boot\_assets](#output\_network\_boot\_assets) | Image Factory iPXE URL and matching on-disk installer image by node class. |
| <a name="output_schematic_ids"></a> [schematic\_ids](#output\_schematic\_ids) | Image Factory schematic IDs by class. |
| <a name="output_talos_health_checked"></a> [talos\_health\_checked](#output\_talos\_health\_checked) | True when the requested provider health check completed. |
| <a name="output_talosconfig"></a> [talosconfig](#output\_talosconfig) | Talos CLI client configuration with control-plane endpoint fan-out. |
<!-- END_TF_DOCS -->
