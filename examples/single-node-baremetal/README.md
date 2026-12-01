# Single-node OVH bare metal

This example wires a single control plane to an imported dedicated server and enables the Tailscale firewall. It is the Tier 2 dedicated-server configuration. Configure OVH and Tailscale providers in the calling environment. Set the tailnet and cluster endpoint in tfvars and use an encrypted backend for state. Before the first apply, import the server service name into `module.node.ovh_dedicated_server.this`.

Use the same extension order, kernel args, versions, pool label, volume patches and manifests as your current configuration when evaluating a migration. The example defaults describe a fresh installation. Verify the plan against existing state before making the switch.

<!-- BEGIN_TF_DOCS -->
## Requirements

| Name | Version |
|------|---------|
| <a name="requirement_terraform"></a> [terraform](#requirement\_terraform) | >= 1.6.0 |
| <a name="requirement_ovh"></a> [ovh](#requirement\_ovh) | ~> 2.10 |
| <a name="requirement_tailscale"></a> [tailscale](#requirement\_tailscale) | >= 0.29.0, < 1.0 |
| <a name="requirement_talos"></a> [talos](#requirement\_talos) | ~> 0.12.0 |

## Providers

No providers.

## Modules

| Name | Source | Version |
|------|--------|---------|
| <a name="module_core"></a> [core](#module\_core) | ../.. | n/a |
| <a name="module_node"></a> [node](#module\_node) | ../../modules/node-ovh-baremetal | n/a |

## Resources

No resources.

## Inputs

| Name | Description | Type | Default | Required |
|------|-------------|------|---------|:--------:|
| <a name="input_cluster_endpoint"></a> [cluster\_endpoint](#input\_cluster\_endpoint) | Required stable Kubernetes API URL. Typically the single-node tailnet FQDN. | `string` | n/a | yes |
| <a name="input_tailnet"></a> [tailnet](#input\_tailnet) | DNS suffix of the tailnet before .ts.net. | `string` | n/a | yes |
| <a name="input_config_patches"></a> [config\_patches](#input\_config\_patches) | Additional consumer-owned Talos patches for volume configuration and backup API permissions. | `list(string)` | `[]` | no |
| <a name="input_extensions"></a> [extensions](#input\_extensions) | Ordered Image Factory extensions, preserved from a previous installation on migration. | `list(string)` | <pre>[<br/>  "siderolabs/amd-ucode",<br/>  "siderolabs/zfs",<br/>  "siderolabs/tailscale"<br/>]</pre> | no |
| <a name="input_hostname"></a> [hostname](#input\_hostname) | Stable machine and Tailscale hostname. | `string` | `"example-talos"` | no |
| <a name="input_inline_manifests"></a> [inline\_manifests](#input\_inline\_manifests) | Additional non-secret storage and backup manifests from the consumer. | `list(object({ name = string, contents = string }))` | `[]` | no |
| <a name="input_kernel_args"></a> [kernel\_args](#input\_kernel\_args) | Ordered schematic kernel arguments. | `list(string)` | `[]` | no |
| <a name="input_ovh_subsidiary"></a> [ovh\_subsidiary](#input\_ovh\_subsidiary) | Subsidiary where the existing server was ordered. | `string` | `"FR"` | no |
| <a name="input_pool_name"></a> [pool\_name](#input\_pool\_name) | Name of the ZFS mirror selected by the storage label. | `string` | `"tank"` | no |
| <a name="input_storage_label_key"></a> [storage\_label\_key](#input\_storage\_label\_key) | Label shared by the pool Job and StorageClass. Null for nodes without a pool. | `string` | `null` | no |
| <a name="input_talos_version"></a> [talos\_version](#input\_talos\_version) | Supported Talos release with v prefix. | `string` | `"v1.13.5"` | no |
| <a name="input_upgrade_mode"></a> [upgrade\_mode](#input\_upgrade\_mode) | Lifecycle mode for both the adapter and the core. | `string` | `"upgrade"` | no |

## Outputs

| Name | Description |
|------|-------------|
| <a name="output_kubeconfig"></a> [kubeconfig](#output\_kubeconfig) | Administrative kubeconfig for the example. |
| <a name="output_talosconfig"></a> [talosconfig](#output\_talosconfig) | Administrative talosconfig for the example. |
<!-- END_TF_DOCS -->
