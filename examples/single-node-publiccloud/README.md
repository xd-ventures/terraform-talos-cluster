# single-node-publiccloud

This Tier 1 fixture starts 1 control-plane VM(s) in the dedicated e2e project
and joins the dedicated e2e tailnet. Each run needs a unique fixture name,
remote state key and the credentials described in the
[fixture guide](../../fixtures/publiccloud/README.md).

<!-- BEGIN_TF_DOCS -->
## Requirements

| Name | Version |
|------|---------|
| <a name="requirement_terraform"></a> [terraform](#requirement\_terraform) | >= 1.10.0 |
| <a name="requirement_openstack"></a> [openstack](#requirement\_openstack) | ~> 3.0 |
| <a name="requirement_tailscale"></a> [tailscale](#requirement\_tailscale) | >= 0.29.0, < 1.0 |
| <a name="requirement_talos"></a> [talos](#requirement\_talos) | ~> 0.12.0 |

## Providers

No providers.

## Modules

| Name | Source | Version |
|------|--------|---------|
| <a name="module_fixture"></a> [fixture](#module\_fixture) | ../../fixtures/publiccloud | n/a |

## Resources

No resources.

## Inputs

| Name | Description | Type | Default | Required |
|------|-------------|------|---------|:--------:|
| <a name="input_fixture_name"></a> [fixture\_name](#input\_fixture\_name) | Unique per-run DNS label starting with e2e-. Used on cloud resources and devices. | `string` | n/a | yes |
| <a name="input_tailnet_dns_label"></a> [tailnet\_dns\_label](#input\_tailnet\_dns\_label) | MagicDNS suffix of the dedicated e2e tailnet without .ts.net. | `string` | n/a | yes |
| <a name="input_extensions"></a> [extensions](#input\_extensions) | Official Talos extensions for the VM class. Keep the Tailscale extension when testing a schematic change. | `list(string)` | <pre>[<br/>  "siderolabs/tailscale"<br/>]</pre> | no |
| <a name="input_genesis_image_url"></a> [genesis\_image\_url](#input\_genesis\_image\_url) | Boot disk URL captured from the initial apply for a staged upgrade. | `string` | `null` | no |
| <a name="input_kubernetes_version"></a> [kubernetes\_version](#input\_kubernetes\_version) | Supported Kubernetes version for this fixture. | `string` | `"1.36.2"` | no |
| <a name="input_talos_version"></a> [talos\_version](#input\_talos\_version) | Desired Talos version, including the leading v. | `string` | `"v1.13.5"` | no |
| <a name="input_upgrade_mode"></a> [upgrade\_mode](#input\_upgrade\_mode) | Set upgrade after installing the initial version and saving talosconfig. | `string` | `"reinstall"` | no |

## Outputs

| Name | Description |
|------|-------------|
| <a name="output_image_url"></a> [image\_url](#output\_image\_url) | Desired Factory boot image URL. Capture before an upgrade. |
| <a name="output_instance_ids"></a> [instance\_ids](#output\_instance\_ids) | Per-node Nova IDs to verify in-place upgrades preserve the VMs. |
| <a name="output_kubeconfig"></a> [kubeconfig](#output\_kubeconfig) | Fixture Kubernetes client credentials. |
| <a name="output_talosconfig"></a> [talosconfig](#output\_talosconfig) | Fixture Talos CLI credentials. |
<!-- END_TF_DOCS -->
