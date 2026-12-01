# node-ovh-baremetal

OVH dedicated-server node adapter: the BYOI reinstall machinery (config drive, reinstall task, replace trigger), kept adapter-internal. **Tier 2 for e2e**: validate + mocked `tofu test` per PR + periodic manual real-hardware validation (monthly-billed hardware cannot be provisioned per-PR; #337 tracks the hourly Metal spike).

Instantiate the adapter once per server with stable map keys. Import the existing dedicated server at `module.<adapter>["<key>"].ovh_dedicated_server.this` before applying. Supply a machine configuration rendered for that server. It can contain a single-use Tailscale key and must stay in protected state.

The Image Factory OpenStack URL supplies the schematic. OVH boots it as `byoi_64` with the GRUB EFI path. The default qcow2 URL replaces the compressed raw suffix. OVH decodes base64 user data before writing the config drive. A fresh instance ID forces config-drive regeneration on each requested reinstall.

Wire `replace_trigger_id` to the core's key and cleanup for that node. Feed the resulting config and cleanup handle back to the adapter. Use `provisioned_handle` only for post-install operations. These separate graph edges allow config rendering before installation and device lookup afterwards. Avoid a module-wide `depends_on`.

In `upgrade` mode, version and extension changes use the core's staged upgrade path. In `reinstall` mode, changing the image schedules BYOI. The node's hostname, image type and explicit generation also drive reinstall. The generation belongs to one node. Cluster names, endpoints, CIDRs, config content and expiring auth keys are excluded from this trigger. A consumer migrating an existing server must inspect the moves-only plan before applying.

Set `zone` to a provider-qualified site and pass the returned labels to the node. Leave it unset to preserve single-node configuration. Spread stateless replicas across zones only when the workload tolerates inter-site latency. Use topology-aware routing for local service traffic. Keep synchronous storage replicas on the same low-latency provider network.

For emergency access the `scripts/` directory contains the OVH iKVM, rescue-boot, normal-boot, task and config-drive inspection helpers. Pass the server service name explicitly to the API helpers or run from a consumer exposing `server_id`. They use the operator's OVH credentials and the `ovh` Python package.

Addressable as `xd-ventures/cluster/talos//modules/node-ovh-baremetal` (git fallback:
`git::https://github.com/xd-ventures/terraform-talos-cluster.git//modules/node-ovh-baremetal?ref=vX.Y.Z`).

### Adopting existing state

`adopted_reinstall_trigger` accepts the old dedicated-server module's original ordered tuple. Use it only to move the existing `terraform_data` resource without replacing the node. Cluster-wide slots retain the values recorded at install. Image selection, per-node settings and the explicit reinstall generation can still request reinstallation. A fresh server uses named trigger fields. Check for a moves-only plan before applying this migration. Removing the adoption tuple changes trigger identity and belongs in a planned reinstall window.

<!-- BEGIN_TF_DOCS -->
## Requirements

| Name | Version |
|------|---------|
| <a name="requirement_terraform"></a> [terraform](#requirement\_terraform) | >= 1.6.0 |
| <a name="requirement_ovh"></a> [ovh](#requirement\_ovh) | ~> 2.10 |

## Providers

| Name | Version |
|------|---------|
| <a name="provider_ovh"></a> [ovh](#provider\_ovh) | ~> 2.10 |
| <a name="provider_terraform"></a> [terraform](#provider\_terraform) | n/a |

## Modules

No modules.

## Resources

| Name | Type |
|------|------|
| [ovh_dedicated_server.this](https://registry.terraform.io/providers/ovh/ovh/latest/docs/resources/dedicated_server) | resource |
| [ovh_dedicated_server_reinstall_task.this](https://registry.terraform.io/providers/ovh/ovh/latest/docs/resources/dedicated_server_reinstall_task) | resource |
| [terraform_data.reinstall](https://registry.terraform.io/providers/hashicorp/terraform/latest/docs/resources/data) | resource |

## Inputs

| Name | Description | Type | Default | Required |
|------|-------------|------|---------|:--------:|
| <a name="input_disk_image"></a> [disk\_image](#input\_disk\_image) | Talos Image Factory OpenStack disk image URL for this node's schematic. | `string` | n/a | yes |
| <a name="input_hostname"></a> [hostname](#input\_hostname) | Static machine hostname for this server and config drive. | `string` | n/a | yes |
| <a name="input_machine_configuration"></a> [machine\_configuration](#input\_machine\_configuration) | Rendered machine configuration, including this node's single-use tailnet identity when enabled. | `string` | n/a | yes |
| <a name="input_ovh_subsidiary"></a> [ovh\_subsidiary](#input\_ovh\_subsidiary) | OVH subsidiary where the server was ordered (e.g., FR, DE, ES, GB, CA, US) | `string` | n/a | yes |
| <a name="input_adopted_reinstall_trigger"></a> [adopted\_reinstall\_trigger](#input\_adopted\_reinstall\_trigger) | Original 19-field reinstall tuple for adopting a dedicated server from the pre-extraction module. New deployments leave it null. | <pre>tuple([<br/>    string, string, string, string, string, string, string, string, string, string,<br/>    bool, string, string, string, string, string, string, string, bool<br/>  ])</pre> | `null` | no |
| <a name="input_identity_ready"></a> [identity\_ready](#input\_identity\_ready) | Per-node cleanup handle returned by talos-core. OVH reads the config drive after identity cleanup finishes. | `string` | `""` | no |
| <a name="input_monitoring_enabled"></a> [monitoring\_enabled](#input\_monitoring\_enabled) | Enable or disable OVH monitoring for the server | `bool` | `false` | no |
| <a name="input_reinstall_generation"></a> [reinstall\_generation](#input\_reinstall\_generation) | Per-server installation generation. Advance only to request a fresh installation on this node. | `string` | `"1"` | no |
| <a name="input_server_state"></a> [server\_state](#input\_server\_state) | Desired state of the server (ok, disabled, etc.) | `string` | `"ok"` | no |
| <a name="input_upgrade_mode"></a> [upgrade\_mode](#input\_upgrade\_mode) | In upgrade mode the cluster core handles version and schematic changes in place. | `string` | `"reinstall"` | no |
| <a name="input_use_raw_image"></a> [use\_raw\_image](#input\_use\_raw\_image) | Use compressed raw BYOI instead of qcow2. | `bool` | `false` | no |
| <a name="input_zone"></a> [zone](#input\_zone) | Optional provider-qualified site used for topology.kubernetes.io/zone, for example ovh-gra. | `string` | `null` | no |

## Outputs

| Name | Description |
|------|-------------|
| <a name="output_installation_image"></a> [installation\_image](#output\_installation\_image) | Resolved adapter-specific image URL. |
| <a name="output_provisioned_handle"></a> [provisioned\_handle](#output\_provisioned\_handle) | Reinstall task ID. Device lookup and live apply consume this ordering dependency. |
| <a name="output_public_ip"></a> [public\_ip](#output\_public\_ip) | Address of the imported server, available before config injection. |
| <a name="output_replace_trigger_id"></a> [replace\_trigger\_id](#output\_replace\_trigger\_id) | Changes only on a fresh install of this node. Use this upstream of identity creation. |
| <a name="output_server_id"></a> [server\_id](#output\_server\_id) | OVH service name of the imported server. |
| <a name="output_server_name"></a> [server\_name](#output\_server\_name) | Current OVH display name. |
| <a name="output_server_state"></a> [server\_state](#output\_server\_state) | Current state reported by OVH. |
| <a name="output_topology_labels"></a> [topology\_labels](#output\_topology\_labels) | Labels to pass into the matching talos-core node's topology\_labels. |
<!-- END_TF_DOCS -->
