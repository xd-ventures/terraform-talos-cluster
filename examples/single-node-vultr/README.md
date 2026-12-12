# Single-node Vultr Cloud Compute

Run one schedulable Talos control plane with Cilium in Frankfurt. Its reserved public IPv4 is the cluster endpoint. A Vultr firewall permits the operator's single IPv4 address to reach TCP 50000 for Talos and TCP 6443 for Kubernetes. Run OpenTofu and both clients from that address.

## Plan and install

From this directory, set `VULTR_API_KEY` through your credential manager and `TF_VAR_operator_ipv4` to your public IPv4 without a prefix. The key needs permission to manage Cloud Compute instances, private ISOs, reserved IPs and firewall groups and rules. This OpenTofu example declares zero Tailscale provider instances because its management path uses Vultr IPv4. The example uses local state by default. Keep state, plans and client credentials private. [OpenTofu provider instances](https://opentofu.org/docs/language/providers/configuration/) · [Vultr API access controls](https://docs.vultr.com/platform/api/manage-api-access-control)

```sh
umask 077
tofu init
tofu plan -out=install.tfplan
tofu apply install.tfplan
```

Vultr imports the native amd64 Talos ISO before starting the VM. The account needs one free private ISO slot. Image Factory serves the ISO directly from `pxe.factory.talos.dev`, which meets Vultr’s requirement for a download without redirects. The provisioning host sends the first configuration through the firewalled Talos API, including the platform-specific Image Factory installer for `/dev/vda`. The installed system uses the Vultr platform for its network metadata. Once Talos boots from disk, the core bootstraps etcd and fetches the Kubernetes credentials. [Vultr ISO requirements](https://docs.vultr.com/how-to-upload-and-use-custom-isos-on-vultr) · [Image Factory download handling](https://github.com/siderolabs/image-factory/blob/main/internal/frontend/http/api/image.go)

```sh
client_dir=$(mktemp -d)
export TALOSCONFIG="$client_dir/talosconfig" KUBECONFIG="$client_dir/kubeconfig"
tofu output -raw talosconfig > "$TALOSCONFIG"
tofu output -raw kubeconfig > "$KUBECONFIG"
talosctl version --short
kubectl wait --for=create "node/${TF_VAR_cluster_name:-talos-vultr}" --timeout=10m
kubectl wait --for=condition=Ready nodes --all --timeout=10m
kubectl -n kube-system rollout status daemonset/cilium --timeout=10m
```

The example covers a fresh installation. The VM keeps its original boot medium when the requested Talos version changes. Upgrade an installed node through the Talos API with the matching Vultr installer image. Replacing this single control plane erases its local cluster data.

## Teardown

Cloud Compute and the reserved IPv4 accrue separate hourly charges. Destroy the example after the test, then check in Vultr that its instance, boot ISO, reserved IP and firewall group are gone. Use the same state and credentials if an apply stops partway through. [Reserved IP billing](https://docs.vultr.com/support/products/network/reserved-ips/are-reserved-ips-free)

```sh
tofu destroy
```

Vultr can acknowledge VM deletion while the reserved IPv4 still shows the VM as its owner. If `tofu destroy` reports “The server must be closed to detach this IP”, wait for the instance association to clear in Vultr and repeat `tofu destroy` from the same directory. The state retains the resources that still need deletion. [Provider deletion behavior](https://github.com/vultr/terraform-provider-vultr/blob/v2.34.0/vultr/resource_vultr_reserved_ip.go)

```sh
rm -f -- install.tfplan "$TALOSCONFIG" "$KUBECONFIG"
rmdir -- "$client_dir"
```

<!-- BEGIN_TF_DOCS -->
## Requirements

| Name | Version |
|------|---------|
| <a name="requirement_terraform"></a> [terraform](#requirement\_terraform) | >= 1.10.0 |
| <a name="requirement_tailscale"></a> [tailscale](#requirement\_tailscale) | >= 0.29.0, < 1.0 |
| <a name="requirement_talos"></a> [talos](#requirement\_talos) | ~> 0.12.0 |
| <a name="requirement_vultr"></a> [vultr](#requirement\_vultr) | ~> 2.34 |

## Providers

| Name | Version |
|------|---------|
| <a name="provider_vultr"></a> [vultr](#provider\_vultr) | ~> 2.34 |

## Modules

| Name | Source | Version |
|------|--------|---------|
| <a name="module_cluster"></a> [cluster](#module\_cluster) | ../.. | n/a |
| <a name="module_node"></a> [node](#module\_node) | ../../modules/node-vultr | n/a |

## Resources

| Name | Type |
|------|------|
| [vultr_firewall_group.node](https://registry.terraform.io/providers/vultr/vultr/latest/docs/resources/firewall_group) | resource |
| [vultr_firewall_rule.management](https://registry.terraform.io/providers/vultr/vultr/latest/docs/resources/firewall_rule) | resource |
| [vultr_iso_private.talos](https://registry.terraform.io/providers/vultr/vultr/latest/docs/resources/iso_private) | resource |

## Inputs

| Name | Description | Type | Default | Required |
|------|-------------|------|---------|:--------:|
| <a name="input_operator_ipv4"></a> [operator\_ipv4](#input\_operator\_ipv4) | Public IPv4 of the host running OpenTofu, talosctl and kubectl. Only this /32 receives management access. | `string` | n/a | yes |
| <a name="input_cluster_name"></a> [cluster\_name](#input\_cluster\_name) | Unique DNS label for the single control plane and its Vultr resources. | `string` | `"talos-vultr"` | no |
| <a name="input_kubernetes_version"></a> [kubernetes\_version](#input\_kubernetes\_version) | Kubernetes release supported by the selected Talos version. | `string` | `"1.36.2"` | no |
| <a name="input_plan"></a> [plan](#input\_plan) | Vultr Cloud Compute plan. The default has two vCPUs and 4 GiB RAM. | `string` | `"vc2-2c-4gb"` | no |
| <a name="input_region"></a> [region](#input\_region) | Vultr region for the example. | `string` | `"fra"` | no |
| <a name="input_talos_version"></a> [talos\_version](#input\_talos\_version) | Talos release for the boot ISO and disk installer. | `string` | `"v1.13.5"` | no |

## Outputs

| Name | Description |
|------|-------------|
| <a name="output_kubeconfig"></a> [kubeconfig](#output\_kubeconfig) | Administrative Kubernetes client configuration. |
| <a name="output_public_ip"></a> [public\_ip](#output\_public\_ip) | Reserved IPv4 used by the single control plane. |
| <a name="output_talosconfig"></a> [talosconfig](#output\_talosconfig) | Talos CLI credentials for the cluster. |
<!-- END_TF_DOCS -->
