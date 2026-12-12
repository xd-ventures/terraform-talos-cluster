# node-ovh-publiccloud

This adapter boots one Nova instance per node from a private Glance image.
The caller supplies stable node keys, per-class Factory image URLs,
and sensitive machine configurations. Configure OpenStack in the caller.

## Boot and replacement

The adapter allocates Neutron ports before rendering user data. This lets
talos-core use the public addresses in certificate SANs without depending on
Nova. Pass the rendered configs back into the adapter and the instance handles
into bootstrap. Keep state, plans and API credentials private. Nova metadata
contains the complete machine config, including node credentials. Limit access
to the project and its metadata service accordingly.

Talos reads plain machine config via Nova user data at `169.254.169.254`.
Boot may log an initial metadata fetch failure while DHCP converges. OVH
publishes the external address in `network_data.json`. Changing a node's flavor, network ports, class image or explicit
`install_generation` starts a fresh installation. Its generation is allocated
before rendering the machine config, so talos-core can issue a fresh single-use
auth key. Cleanup must finish before the adapter passes the new config to
Nova. Ordinary config edits use the Talos API. For an in-place OS upgrade keep
the genesis image pinned until the next planned replacement.

## Image preparation

The runner downloads a version- and schematic-specific qcow2 directly from
the Talos Image Factory. Glance receives a private, checksum-verified upload.
Factory also serves raw.xz for this platform. The adapter requests the qcow2
sibling so runners can skip local decompression and conversion. The provider
replaces an image when its source URL changes.

## Underlay

Select the fabric explicitly. On Ext-Net only the selected WireGuard UDP
listener is admitted. Operators use their e2e tailnet to reach Talos and
Kubernetes. Both encrypted fabric modes require the corresponding transport
in the machine config. For a private comparison arm set private_network_cidr
to provision a second Neutron network, subnet and port per node in a region
that supports tenant networks. The private subnet has DHCP and no default
gateway. Common and control-plane security groups restrict each mesh port
by peer role. Pin etcd and kubelet to the intended subnet in talos-core.

The initial boot trial validated metadata and image format in GRA11. The
[three-node example](../../examples/ha-3cp-publiccloud/) exercises the full
adapter. Its live health and teardown checks are [release criteria](https://github.com/xd-ventures/terraform-talos-cluster/issues/84).

## Scheduler topology

Pass one provider-qualified site per regional adapter, such as `zone = "ovh-gra"`. Wire `topology_labels[key]` into the corresponding core node's `topology_labels`. Each node receives `topology.kubernetes.io/zone` via its machine config. For multiple providers in the same city, use separate provider-qualified values. Leaving the site unset emits an empty label map.

A stateless replicated workload can set `topologySpreadConstraints` with that topology key, `maxSkew: 1` and `whenUnsatisfiable: ScheduleAnyway` while a second site is unavailable. Use `DoNotSchedule` only if loss of replica capacity is preferable to co-location. Topology-aware Service routing can prefer a nearby ready endpoint. Keep a node-local PV's workload on its owning node. For synchronous storage replication, place workers on a measured, low-latency network within one provider. [Placement guidance](../../docs/network-placement.md)

<!-- BEGIN_TF_DOCS -->
## Requirements

| Name | Version |
|------|---------|
| <a name="requirement_terraform"></a> [terraform](#requirement\_terraform) | >= 1.6.0 |
| <a name="requirement_openstack"></a> [openstack](#requirement\_openstack) | ~> 3.0 |

## Providers

| Name | Version |
|------|---------|
| <a name="provider_openstack"></a> [openstack](#provider\_openstack) | ~> 3.0 |
| <a name="provider_terraform"></a> [terraform](#provider\_terraform) | n/a |

## Modules

No modules.

## Resources

| Name | Type |
|------|------|
| [openstack_compute_instance_v2.node](https://registry.terraform.io/providers/terraform-provider-openstack/openstack/latest/docs/resources/compute_instance_v2) | resource |
| [openstack_images_image_v2.talos](https://registry.terraform.io/providers/terraform-provider-openstack/openstack/latest/docs/resources/images_image_v2) | resource |
| [openstack_networking_network_v2.private](https://registry.terraform.io/providers/terraform-provider-openstack/openstack/latest/docs/resources/networking_network_v2) | resource |
| [openstack_networking_port_v2.private](https://registry.terraform.io/providers/terraform-provider-openstack/openstack/latest/docs/resources/networking_port_v2) | resource |
| [openstack_networking_port_v2.public](https://registry.terraform.io/providers/terraform-provider-openstack/openstack/latest/docs/resources/networking_port_v2) | resource |
| [openstack_networking_secgroup_rule_v2.encrypted_mesh](https://registry.terraform.io/providers/terraform-provider-openstack/openstack/latest/docs/resources/networking_secgroup_rule_v2) | resource |
| [openstack_networking_secgroup_rule_v2.mesh](https://registry.terraform.io/providers/terraform-provider-openstack/openstack/latest/docs/resources/networking_secgroup_rule_v2) | resource |
| [openstack_networking_secgroup_v2.cp](https://registry.terraform.io/providers/terraform-provider-openstack/openstack/latest/docs/resources/networking_secgroup_v2) | resource |
| [openstack_networking_secgroup_v2.node](https://registry.terraform.io/providers/terraform-provider-openstack/openstack/latest/docs/resources/networking_secgroup_v2) | resource |
| [openstack_networking_secgroup_v2.public](https://registry.terraform.io/providers/terraform-provider-openstack/openstack/latest/docs/resources/networking_secgroup_v2) | resource |
| [openstack_networking_subnet_v2.private](https://registry.terraform.io/providers/terraform-provider-openstack/openstack/latest/docs/resources/networking_subnet_v2) | resource |
| [terraform_data.boot_config](https://registry.terraform.io/providers/hashicorp/terraform/latest/docs/resources/data) | resource |
| [terraform_data.generation](https://registry.terraform.io/providers/hashicorp/terraform/latest/docs/resources/data) | resource |
| [openstack_networking_network_v2.external](https://registry.terraform.io/providers/terraform-provider-openstack/openstack/latest/docs/data-sources/networking_network_v2) | data source |

## Inputs

| Name | Description | Type | Default | Required |
|------|-------------|------|---------|:--------:|
| <a name="input_cluster_name"></a> [cluster\_name](#input\_cluster\_name) | Prefix for project-local fixture resources. | `string` | n/a | yes |
| <a name="input_fabric"></a> [fabric](#input\_fabric) | Public underlay mesh transport. tailscale and kubespan allow their encrypted UDP listener on each member. private opens mesh ports only on the private network. | `string` | n/a | yes |
| <a name="input_identity_ready"></a> [identity\_ready](#input\_identity\_ready) | Per-node cleanup handle returned by talos-core before provisioning. | `map(string)` | n/a | yes |
| <a name="input_image_urls"></a> [image\_urls](#input\_image\_urls) | Per-class OpenStack amd64 disk image URLs produced by talos-core. | `map(string)` | n/a | yes |
| <a name="input_machine_configurations"></a> [machine\_configurations](#input\_machine\_configurations) | Per-node rendered Talos machine configuration for native Nova user\_data. | `map(string)` | n/a | yes |
| <a name="input_nodes"></a> [nodes](#input\_nodes) | Stable node keys shared with talos-core. Both roles require an image class. | <pre>map(object({<br/>    hostname           = string<br/>    role               = string<br/>    node_class         = string<br/>    flavor             = optional(string, "d2-4")<br/>    install_generation = optional(string, "1")<br/>  }))</pre> | n/a | yes |
| <a name="input_external_network_name"></a> [external\_network\_name](#input\_external\_network\_name) | OVH regional network providing public underlay addresses. | `string` | `"Ext-Net"` | no |
| <a name="input_private_network_cidr"></a> [private\_network\_cidr](#input\_private\_network\_cidr) | Optional IPv4 subnet for the provider-private comparison arm. Use a range distinct from pod, service, and tailnet ranges. | `string` | `null` | no |
| <a name="input_tags"></a> [tags](#input\_tags) | Ownership and expiry tags for the fixture sweeper. | `set(string)` | `[]` | no |
| <a name="input_zone"></a> [zone](#input\_zone) | Provider-qualified site shared by this regional adapter's nodes, for example ovh-gra. Leave unset to omit topology labels. | `string` | `null` | no |

## Outputs

| Name | Description |
|------|-------------|
| <a name="output_provisioned_handles"></a> [provisioned\_handles](#output\_provisioned\_handles) | Per-node Nova instance IDs. Wait on this output before bootstrap. |
| <a name="output_public_ips"></a> [public\_ips](#output\_public\_ips) | IPv4 underlay addresses allocated before Nova consumes machine configs. |
| <a name="output_replace_trigger_ids"></a> [replace\_trigger\_ids](#output\_replace\_trigger\_ids) | Per-node installation generation, available before config injection and key creation. |
| <a name="output_topology_labels"></a> [topology\_labels](#output\_topology\_labels) | Labels by node key, available before config rendering and instance creation. |
<!-- END_TF_DOCS -->
