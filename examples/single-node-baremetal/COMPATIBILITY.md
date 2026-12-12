# Single-node render evidence

On 2026-11-30 the single-node example and the consumer's local bare-metal module produced byte-identical machine configuration with the Talos provider 0.12.0. The comparison used one ephemeral PKI for both renders and compared the full strings in memory. OVH and Tailscale were mocked. No live node or API credential was used.

The reference used a control plane named `example-talos`, the stable endpoint `https://example-talos.example.ts.net:6443`, Talos v1.13.5, Kubernetes 1.36.2, Cilium 1.20.5, the default extension order, the default pod/service CIDRs and firewall enabled. The node had the ZFS kernel module, a static hostname and a single-use fixture Tailscale key. Optional pool and backup workloads were disabled.

To check your own migration, obtain the ordered config patches from your current module for the fixture above. Render those patches with `talos_machine_configuration` using the same machine secrets, versions, role and endpoint as the example. Compare its entire `machine_configuration` value to the core's output, including inline manifest strings and firewall documents. Key material and generated machine configurations belong only in the temporary comparison workspace.

A consumer with storage or backups enabled must also supply its existing label, machine patches and complete inline manifests and verify its own plan. For a state-only adoption, review the plan for address moves and run a clean post-apply plan. The fixture establishes render compatibility for these inputs.

A second comparison exercised the consumer's optional pool and backup workloads. It enabled the mirror on two fixture disks, supplied the consumer's storage label, EPHEMERAL VolumeConfig, Talos backup API access, and both templated inline manifests. The VolumeConfig document must precede the firewall documents to preserve byte order. With that ordering, the full rendered payload passed the same equality check.

The 2026-12-01 comparison also included the consumer's loopback etcd metrics listener (`listen-metrics-urls = http://127.0.0.1:2381`). The real-provider comparison passed with the listener, ZFS job and backup manifests enabled.
