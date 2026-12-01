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

The paid fixture workflow is a separate, maintainer-triggered check. Its entry points are `examples/single-node-publiccloud` and `examples/ha-3cp-publiccloud` as those examples land. Each accepted entry has one declared node topology and upgrade mode per matrix row. Changing an input on a Tier 1 configuration creates a new interaction to evaluate for promotion. Adding an unlisted example exercises the credential-free path only.

Verify each live run from initial apply through steady state (Ready nodes, expected etcd membership and workload networking), staged upgrade if selected, post-upgrade health, and deletion of the tagged resources. Publish redacted results and elapsed times. Include failed assertions and teardown outcomes. Use the independent e2e project, identity, state and tailnet with the protected environment. Keep monthly dedicated hardware, optional fabrics and arbitrary combinations in the Tier 2 path. [Fixture credential boundaries](SECURITY.md) · [Support policy](SUPPORT.md)

[Paid fixture runner, TTL sweeper and usage alerts](scripts/e2e/README.md)
