# Configuration support

Tier 1 provides end-to-end coverage for the blessed OVH Public Cloud examples. The path to Tier 1 is to contribute a working example, its assertions and a cost-bounded teardown. Maintainers review the combination as a new entry in the paid test matrix. [Contribution guide](CONTRIBUTING.md)

| Configuration | Coverage |
| --- | --- |
| Single-node and three-control-plane OVH Public Cloud examples | Tier 1 target. Protected fixture runs verify provisioning, Kubernetes, etcd, upgrades and teardown as those workflows are enabled. |
| Single-node dedicated server | Tier 2. CI validates and tests the adapter contract. Maintainers periodically exercise the configuration on dedicated hardware. |
| Other node mixes, storage variants, KubeSpan and provider-private fabrics | Tier 2. Input validation, plan contracts and occasional manual runs. Community-supported. |

The dedicated server example documents the persistent deployment shape. Monthly-billed hardware currently requires manual validation. The hourly Metal experiment uses OpenStack to boot a Glance image on physical hardware. Success and cost review can qualify the tested Public Cloud example for hardware coverage. The dedicated adapter needs its own live reinstall-task evidence on disposable dedicated hardware before promotion. Public Cloud examples count as covered only when a passing fixture run is recorded for the configuration.

For a bug report, include the module tag, example or node roles used, OpenTofu version, Talos and Kubernetes versions, and the failing operation. Remove credentials, machine configs, generated plans and infrastructure identifiers from reports.
