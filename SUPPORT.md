# Configuration support

The two OVH Public Cloud examples are the Tier 1 targets. To qualify a configuration, contribute a working example, its assertions and a cost-bounded teardown, then record a passing protected run for that topology. [Contribution guide](CONTRIBUTING.md) · [Test matrix](TESTING.md#end-to-end-matrix)

| Configuration | Coverage |
| --- | --- |
| [Single-node](examples/single-node-publiccloud) and [three-control-plane](examples/ha-3cp-publiccloud) OVH Public Cloud examples | Tier 1 targets. Live install, health, staged upgrades and teardown are pending the protected runs. [Release criteria](https://github.com/xd-ventures/terraform-talos-cluster/issues/84) · [Fixture run history](https://github.com/xd-ventures/terraform-talos-cluster/actions/workflows/e2e.yml) |
| Single-node dedicated server | Tier 2. CI validates and tests the adapter contract. Maintainers periodically exercise the configuration on dedicated hardware. |
| [Single-node Vultr Cloud Compute](examples/single-node-vultr/) | Tier 2. A Frankfurt VM passed live installation, Talos health, Cilium readiness and workload DNS. CI checks the adapter, ISO URL and management firewall with mock providers. [Live test record](https://github.com/xd-ventures/terraform-talos-cluster/issues/86) |
| Other node mixes, storage variants, KubeSpan and provider-private fabrics | Tier 2. Input validation, plan contracts and occasional manual runs. Community-supported. |

The [hosted six-node test](TESTING.md#hosted-rolling-upgrade-control) exercises the rolling-upgrade driver on QEMU. The [dedicated server example](examples/single-node-baremetal) documents the persistent deployment shape. Monthly-billed hardware currently requires manual validation. The hourly Metal experiment uses OpenStack to boot a Glance image on physical hardware. Success and cost review can qualify the tested Public Cloud example for hardware coverage. The dedicated adapter needs its own live reinstall-task evidence on disposable dedicated hardware before promotion.

For a bug report, include the module tag, example or node roles used, OpenTofu version, Talos and Kubernetes versions, and the failing operation. Remove credentials, machine configs, generated plans and infrastructure identifiers from reports.
