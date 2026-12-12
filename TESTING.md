# Testing the module

Every pull request runs credential-free checks. From the repository root, initialize the local modules, validate, and run their contracts.

```sh
tofu init -backend=false -input=false
tofu validate
tofu test
pre-commit run --all-files
```

CI also initializes and validates every directory under `examples/`. Add an assertion where an option changes patch assembly, role-specific rules, adapter wiring or replacement behavior. Exercise the default and its opt-in form, and include an invalid input if the contract rejects one. Use mock providers for cloud APIs. Config-drive encoding, preserving installer identity on staged upgrades and keeping etcd ingress on control-plane nodes are examples of behaviors that a syntax check alone cannot establish.

## End-to-end matrix

The [Vultr example](examples/single-node-vultr/) documents a separate single-node exercise, its management firewall and teardown. In Frankfurt, the native ISO installed Talos v1.13.5 on the VirtIO disk. Kubernetes v1.36.2 reported one Ready control plane, Cilium became ready, and a workload pod resolved the Kubernetes Service. Those checks passed again after reboot, with zero OpenTofu drift. The plan tests check the direct ISO download URL, configuration delivery over the Talos API and which IPv4 address can reach the management ports. [Live test record](https://github.com/xd-ventures/terraform-talos-cluster/issues/86) · [Adapter tests](tests/vultr_adapter.tftest.hcl) · [Example tests](tests/vultr_example.tftest.hcl)

The protected workflow exercises two checked-in examples, [one control plane](examples/single-node-publiccloud) and [three control planes](examples/ha-3cp-publiccloud). A maintainer can request an install on a same-repository PR with the `run-e2e` label. The workflow rechecks the approved revision and label before checkout. Manual dispatch selects an install, upgrade or sweep. When enabled, the nightly schedule selects an upgrade and the hourly schedule sweeps expired resources. Paid exercises require both `E2E_ENABLED` and `E2E_CLEANUP_ENABLED`. Cleanup can run independently. [Workflow and authorization checks](.github/workflows/e2e.yml)

Each protected exercise runs the single-node example first, then the HA example, in one job with a two-hour limit. A failure in the first example stops the loop. Record the result and teardown for each example actually reached. Adding an unlisted example exercises the credential-free path only.

Verify each live run from initial apply through steady state (Ready nodes, expected etcd membership and workload networking), staged upgrade if selected, post-upgrade health, and deletion of the tagged resources. Publish redacted results and elapsed times. Include failed assertions and teardown outcomes. Use the independent e2e project, identity, state and tailnet with the protected environment. Keep monthly dedicated hardware, optional fabrics and arbitrary combinations in the Tier 2 path. [Fixture credential boundaries](SECURITY.md) · [Support policy](SUPPORT.md)

[Paid fixture runner, TTL sweeper and usage alerts](scripts/e2e/README.md)

### Nightly staged upgrade fixture

Use each hourly Public Cloud example with the same Kubernetes release (1.36.2)
and a fresh Talos v1.13.4 installation. After initial health checks, call
the upgrade hook from the protected fixture runner, once per topology.

```bash
python3 scripts/e2e_upgrade.py --fixture examples/single-node-publiccloud \
  --from-version v1.13.4 --to-version v1.13.5
```

The runner supplies the fixture's kubeconfig and talosconfig as absolute paths
in KUBECONFIG and TALOSCONFIG, the pinned v1.13.5 talosctl client, its e2e
tailnet connection, initialized state, and TF_VAR inputs for the fixture.
The same hook runs against `examples/ha-3cp-publiccloud` when the job reaches
the second example. The fixture runner owns teardown for each, including after failure.

The hook freezes the captured genesis image for Nova and applies three saved
plans. Enabling upgrade mode at N−1 should keep boot IDs unchanged. Changing
the Talos release should reboot every node, and adding the util-linux-tools
extension at the same release should reboot every node onto a new schematic.
Each phase verifies Nova IDs, the kube-system namespace and node UIDs, running
Talos version and schematic. The fresh install and each of the three upgrade
phases must pass the same cluster checks. These cover Ready control planes,
Talos health, Cilium status and agent capabilities, DNS from a new Pod,
and parity between the Talos and Neutron firewall rules. The HA fixture
also checks the three etcd voters over a 60-second window after each phase.
An unexpected provider resource change stops the run before apply.
Only redacted phase and assertion results are emitted. Keep actual plans,
configs and process diagnostics inside the protected fixture job.

For a new supported version pair, verify the client flags, Kubernetes support
range and the e2e extensions in the target Factory catalog before advancing
the scheduled matrix. A local `python3 -m unittest discover -s tests`
exercises the plan and identity assertions independently of cloud credentials.

## Hosted rolling-upgrade control

The Talos rolling upgrade integration job uses six QEMU guests on a disposable GitHub runner. Three control planes and three workers exercise the module runner's bounded worker pool and sequential control-plane upgrades. The verifier observes the actual talosctl processes and issues changing ConfigMap writes directly through the three API servers during the rollout. It also checks boot IDs, node and cluster identity, a matching-version no-op, v1.13.4 to v1.13.5, and a single worker's schematic-only change.

At commit `0878749`, two worker upgrades overlapped and the three control planes upgraded in sequence. The verifier confirmed 287 write rounds with a longest gap of 4.108 seconds. This run used the worker-drain endpoint correction on `main`. The signed `v0.1.1` tag still contains the earlier driver. The protected OVH examples exercise OpenTofu, Glance, Nova and the tailnet. Install and upgrade results for those examples belong in the [public release record](https://github.com/xd-ventures/terraform-talos-cluster/issues/84). [Six-node results](https://github.com/xd-ventures/terraform-talos-cluster/actions/runs/48920371121/job/150457800136) · [Endpoint correction](https://github.com/xd-ventures/terraform-talos-cluster/pull/44) · [Driver at v0.1.1](https://github.com/xd-ventures/terraform-talos-cluster/blob/v0.1.1/modules/talos-core/scripts/rolling_upgrade.py)
