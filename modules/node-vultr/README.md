# Vultr Cloud Compute node

This adapter reserves an IPv4 address, assigns it as the primary address of an amd64 VM, and boots a private Talos maintenance ISO. Pass a Vultr firewall group that permits TCP 50000 only from the provisioning host. Talos accepts its first configuration in maintenance mode. The adapter sends the machine configuration directly to the Talos API. Vultr instance user data stays empty. [Talos on Vultr](https://docs.siderolabs.com/talos/v1.13/platform-specific-installations/cloud-platforms/vultr) · [Vultr custom ISOs](https://docs.vultr.com/how-to-upload-and-use-custom-isos-on-vultr)

Select `platform = "vultr"` for the node class. Import its Image Factory ISO with `vultr_iso_private` using the direct HTTPS asset host, then pass the ISO ID to the adapter. Set `machine.install.image` to the corresponding `installer_image` from the core's `installation_media` output. The [single-node example](../../examples/single-node-vultr/) wires the VirtIO disk and firewall.

The reserved `public_ip` is available before the VM exists. Use it for the cluster endpoint and certificate names. The VM's `replace_trigger_id` is available before the initial configuration. Pass `provisioned_handle` to the core so bootstrap waits for configuration delivery.

After installation the core applies configuration edits. Changing the boot ISO leaves an existing boot disk in place. A replacement VM boots from the supplied ISO and installs the image named in its machine configuration. Replacing the only control plane loses its local etcd data. For a multi-node deployment, the caller also supplies reachable peer addresses, a node fabric and its firewall rules.

Vultr releases the primary IPv4 association asynchronously after VM deletion. If it is still attached during a destroy, repeat the destroy with the same state after the association clears. [Tested teardown procedure](../../examples/single-node-vultr/#teardown)

<!-- BEGIN_TF_DOCS -->
## Requirements

| Name | Version |
|------|---------|
| <a name="requirement_terraform"></a> [terraform](#requirement\_terraform) | >= 1.6.0 |
| <a name="requirement_talos"></a> [talos](#requirement\_talos) | ~> 0.12.0 |
| <a name="requirement_vultr"></a> [vultr](#requirement\_vultr) | ~> 2.34 |

## Providers

| Name | Version |
|------|---------|
| <a name="provider_talos"></a> [talos](#provider\_talos) | ~> 0.12.0 |
| <a name="provider_vultr"></a> [vultr](#provider\_vultr) | ~> 2.34 |

## Modules

No modules.

## Resources

| Name | Type |
|------|------|
| [talos_machine_configuration_apply.install](https://registry.terraform.io/providers/siderolabs/talos/latest/docs/resources/machine_configuration_apply) | resource |
| [vultr_instance.node](https://registry.terraform.io/providers/vultr/vultr/latest/docs/resources/instance) | resource |
| [vultr_reserved_ip.node](https://registry.terraform.io/providers/vultr/vultr/latest/docs/resources/reserved_ip) | resource |

## Inputs

| Name | Description | Type | Default | Required |
|------|-------------|------|---------|:--------:|
| <a name="input_client_configuration"></a> [client\_configuration](#input\_client\_configuration) | Talos client credentials from the core for applying the first machine configuration. | <pre>object({<br/>    ca_certificate     = string<br/>    client_certificate = string<br/>    client_key         = string<br/>  })</pre> | n/a | yes |
| <a name="input_firewall_group_id"></a> [firewall\_group\_id](#input\_firewall\_group\_id) | Vultr firewall group attached at creation. Restrict Talos TCP 50000 to the provisioning host before boot. | `string` | n/a | yes |
| <a name="input_hostname"></a> [hostname](#input\_hostname) | DNS-label hostname and label for the instance and reserved IPv4. | `string` | n/a | yes |
| <a name="input_iso_id"></a> [iso\_id](#input\_iso\_id) | ID of a private Talos installation ISO uploaded to Vultr. A single ISO can be shared across nodes. | `string` | n/a | yes |
| <a name="input_machine_configuration"></a> [machine\_configuration](#input\_machine\_configuration) | Talos machine YAML for the first installation, including the target disk and installer image. | `string` | n/a | yes |
| <a name="input_plan"></a> [plan](#input\_plan) | Vultr amd64 Cloud Compute plan with a local boot disk. | `string` | n/a | yes |
| <a name="input_region"></a> [region](#input\_region) | Vultr region for both the instance and its reserved IPv4. | `string` | n/a | yes |

## Outputs

| Name | Description |
|------|-------------|
| <a name="output_provisioned_handle"></a> [provisioned\_handle](#output\_provisioned\_handle) | VM ID after Talos accepted the initial configuration. Pass this to core bootstrap. |
| <a name="output_public_ip"></a> [public\_ip](#output\_public\_ip) | Reserved primary IPv4 available for endpoint and certificate generation before boot. |
| <a name="output_replace_trigger_id"></a> [replace\_trigger\_id](#output\_replace\_trigger\_id) | VM ID available before first configuration, for minting per-install node identity. |
<!-- END_TF_DOCS -->
