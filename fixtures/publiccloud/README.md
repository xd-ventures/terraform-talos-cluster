# OVH Public Cloud fixture

Run each example from an approved runner in the dedicated e2e tailnet.
The fixtures use Tailscale TUN mode and its MagicDNS name for the seed
control plane. A three-node fixture exercises etcd quorum. The seed endpoint
serves this short-lived fixture and may be unavailable while the seed
reboots. Persistent HA requires a stable API endpoint that can resolve independently
of a single seed node. Talos and Kubernetes APIs stay behind the tailnet.

1. Supply project-scoped OpenStack and e2e Tailscale OAuth environment
   credentials. Provide the cluster's MagicDNS label through the sensitive
   `TF_VAR_tailnet_dns_label`, and a fresh `TF_VAR_fixture_name` per example
   and run. Apply the reviewed e2e policy and authorize the runner tag.
2. Run `tofu init -backend-config=/path/to/e2e-backend.hcl` from the example.
   The private backend settings select the e2e S3 bucket and endpoint, enable
   native locking, and assign this fixture a unique state key.
3. Apply. Keep the plan and all subprocess output private. Export `talosconfig`
   and `kubeconfig` with `tofu output -raw` into mode-0600 temporary files,
   then run `talosctl health`, `kubectl get nodes` and `cilium status --wait`.
4. To exercise a staged upgrade, save the original `image_url` and `instance_ids`.
   Set `TF_VAR_genesis_image_url` to that URL and `TF_VAR_upgrade_mode=upgrade`,
   export `TALOSCONFIG`, set the next supported Talos version and apply. Check
   node health, current version/schematic and that every Nova ID matches the
   original. Avoid changing the initial boot URL during the upgrade.
5. Destroy using the same inputs and state. Check that the project has no
   tagged resources and the ephemeral devices have disconnected before
   deleting the state prefix. Remove the exported client credentials.

<!-- BEGIN_TF_DOCS -->
## Requirements

| Name | Version |
|------|---------|
| <a name="requirement_terraform"></a> [terraform](#requirement\_terraform) | >= 1.6.0 |
| <a name="requirement_openstack"></a> [openstack](#requirement\_openstack) | ~> 3.0 |
| <a name="requirement_tailscale"></a> [tailscale](#requirement\_tailscale) | >= 0.29.0, < 1.0 |
| <a name="requirement_talos"></a> [talos](#requirement\_talos) | ~> 0.12.0 |

## Providers

No providers.

## Modules

| Name | Source | Version |
|------|--------|---------|
| <a name="module_core"></a> [core](#module\_core) | ../../modules/talos-core | n/a |
| <a name="module_nodes"></a> [nodes](#module\_nodes) | ../../modules/node-ovh-publiccloud | n/a |

## Resources

No resources.

## Inputs

| Name | Description | Type | Default | Required |
|------|-------------|------|---------|:--------:|
| <a name="input_controlplanes"></a> [controlplanes](#input\_controlplanes) | Control-plane count for this e2e example. | `number` | n/a | yes |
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

## Tailnet policy

Review the complete [fixture policy](tailnet-policy.hujson) in Git. Validate
its access tests using the dedicated e2e tailnet's policy editor before
applying it there. Restrict key creation to tag:e2e-cp/tag:e2e-worker for
nodes and tag:e2e-ci for the runner. Node keys are single-use, preauthorized
and ephemeral. Tailscale expires disconnected ephemeral devices. The
[scheduled sweeper](../../scripts/e2e/README.md) is the backstop for stranded runs.
