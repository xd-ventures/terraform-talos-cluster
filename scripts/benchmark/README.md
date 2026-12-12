# Fabric benchmark

Run this on three disposable Talos control-plane nodes. Each member needs a local etcd endpoint at 127.0.0.1:2379 and a mounted etcd client identity. Each pair must actively exchange raft traffic. Use the same Talos version, disks, kernel settings and tool image digest across arms.

## Prepare a fixture

Build this directory as a container image, publish it in the e2e registry and record its digest. The runner needs an explicitly selected e2e kubeconfig context. The fixture owner creates a dedicated namespace with `ephemeral-fixture=true` and privileged Pod Security Admission. The helper uses host networking, NET_ADMIN and a read-only Secret containing the etcd CA certificate and client keypair. Set `TALOSCONFIG` to the disposable fixture's client configuration. The preparation command uses its authenticated Talos read API and sends those three files straight to the namespace-scoped Secret. The CA signing key stays on the control plane. Access to these pods grants control over fixture etcd. Restrict namespace access to the gated fixture runner and destroy the fixture after the experiment.

```bash
kubectl --context "$E2E_CONTEXT" create namespace fabric-benchmark
kubectl --context "$E2E_CONTEXT" label namespace fabric-benchmark \
  ephemeral-fixture=true pod-security.kubernetes.io/enforce=privileged
python3 prepare_identity.py --context "$E2E_CONTEXT"
sed "s|BENCH_IMAGE_DIGEST|$BENCH_IMAGE_DIGEST|" fixture.yaml.tmpl |
  kubectl --context "$E2E_CONTEXT" apply -f -
# On either Tailscale arm, give the helper access to the fixture LocalAPI socket.
kubectl --context "$E2E_CONTEXT" -n fabric-benchmark patch ds etcd-benchmark \
  --type strategic --patch-file tailscale-socket.yaml
kubectl --context "$E2E_CONTEXT" -n fabric-benchmark rollout status ds/etcd-benchmark
```

The socket grants access to the local Tailscale daemon of each fixture node. Apply the socket patch only to the two Tailscale arms. The namespace and its privileged helpers must be confined to the disposable test cluster.

Disk-backed emptyDir must be on the same storage device as etcd. The fio sync-write test runs on scratch space. It never writes the WAL. Collect the baseline on the unshaped network first.

```bash
python3 run.py --context "$E2E_CONTEXT" --fabric tailscale-tun --profile baseline > baseline.json
python3 run.py --context "$E2E_CONTEXT" --fabric tailscale-tun --profile metro --interface "$FABRIC_IFACE" > metro.json
python3 run.py --context "$E2E_CONTEXT" --fabric tailscale-tun --profile degraded --interface "$FABRIC_IFACE" > degraded.json
```

Each shaped profile adds a root qdisc on the specified egress interface of every member. Select the interface actually carrying peer traffic. The kernel must provide sch_netem. An existing configured root qdisc causes setup to fail. Metro adds 5 ms ±1 ms per sender, degraded adds 20 ms ±5 ms and 0.1% loss. A pod-local watchdog removes its qdisc after 11 minutes if the runner disconnects. Allow a full fixture teardown if a helper pod dies mid-run. Run one profile at a time per fixture.

Each report gives the worst per-peer and per-member classic-histogram p99 from deltas across a 30,000-write, 100 writes/s load window. All profiles use 32 synchronous clients and the same aggregate rate cap. Four clients can become the bottleneck above 40 ms per write. Each report records the achieved writes/s. A workload timeout leaves the profile incomplete. Idle or missing peers, changed membership, a process restart and unsupported histograms fail the run. Success requires WAL fsync p99 below 10 ms, backend commit below 25 ms, peer RTT below 50 ms, stable leadership, zero failed proposals and a passing small etcdctl performance test. fio measures the disk independently. Retain reports for failed profiles as well. Test metric calculations with `python3 -m unittest discover` from this directory.

Select the actual arm with `--fabric` using `tailscale-tun`, `tailscale-netstack`, `kubespan` or `private-network`. The two Tailscale arms require each etcd member's advertised peer address to belong to the local Tailscale identity. The helpers probe all six directions before and after the write window and repeat every ten seconds during it. A missed or relayed probe fails the run. Sampling continues so the report covers the remaining directions and rounds.

The JSON report uses one-based member numbers in the same order as `members`.
`metrics_window` counts attempted and successful scrapes at each boundary.
A failed scrape names the operation, stage and member. Curl exit 28 appears
as `"reason": "timeout", "exit_code": 28`. A timeout in the outer command
also has reason `timeout`. When a member lacks a valid pair of scrapes,
its entry has `metrics_complete: false`, and `metrics_window.complete` is
false. Other valid member measurements remain available.

`tailscale_paths` and the optional `kubespan_paths` report attempted and
successful directional probes. Each failure records the operation, stage,
round, source, target and reason. A passing path report includes at least
one round before, during and after the write window. The CLI exits with
status 1 when required evidence is missing. Hosted jobs retain the partial
JSON artifact for diagnosis.

For the fabric decision, measure the cross-provider/region topology with NAT and collect the pod-network report below. A passing etcd report is one input to the full cross-provider/NAT comparison. [Fabric decision and required arms](https://github.com/xd-ventures/tf-xd-venture-talos01/issues/333)

## Pod network measurements

Deploy the pod-network DaemonSet alongside the host helpers on the same three fixture nodes. Its iperf3 listener is restricted to the three benchmark pods by a namespace-scoped network policy. Run this command outside of the etcd write window on each arm.

```bash
sed "s|BENCH_IMAGE_DIGEST|$BENCH_IMAGE_DIGEST|" pod-network.yaml.tmpl |
  kubectl --context "$E2E_CONTEXT" apply -f -
kubectl --context "$E2E_CONTEXT" -n fabric-benchmark rollout status ds/pod-network-benchmark
python3 pod_network.py --context "$E2E_CONTEXT" --fabric tailscale-tun > pod-network.json
```

The runner checks Cilium tunnel mode and reads the source agent's BPF ipcache for each remote pod. It queries the host route to that tunnel endpoint. This matters when Kubernetes and Cilium use different node interfaces. The reported VXLAN payload budget is an estimate based on that route MTU, subtracting 50 bytes for an IPv4 outer packet or 70 for IPv6. The separately reported DF size is the largest successful ICMP packet through the pod network, up to the source pod route MTU. The KubeSpan arm queries the Talos-marked route to the Cilium tunnel endpoint. Other fabrics can also depend on policy routing or packet marks. The arm name identifies the operator's selected configuration. The report indicates whether the tunnel endpoint matches the destination node IP and whether its route resolves to a recognized fabric interface.

For each of the six directions the runner measures one TCP stream with a two-second warmup and a ten-second measured interval. Fragment and reassembly deltas are host-wide counters spanning the six sequential throughput tests, excluding the MTU probes. Other traffic on those nodes can affect them. Use otherwise idle disposable nodes and retain the result with the corresponding etcd report. The output uses node ordinals and omits IPs and names.

## Hosted integration

The Talos benchmark integration workflow boots three Talos v1.13.5 QEMU guests with Kubernetes v1.36.2 on one disposable GitHub-hosted Linux runner. The guests use a private bridge, three separate etcd disks and a temporary image registry reachable only on the runner loopback and guest bridge. The job builds the helper image from the reviewed revision, verifies three ready control planes, runs the standard Kubernetes benchmark command, then destroys the guests and registry. It uses no cloud, tailnet or production credentials.

Run it from Actions manually or change the benchmark on a pull request. The job checks that the full criteria report agrees with the command's exit status. The measured latency verdict is available in the job summary and seven-day report artifact. The shared-host topology exercises the Kubernetes entry point. The deployment-shaped provider and NAT decisions remain under [fabric validation](https://github.com/xd-ventures/tf-xd-venture-talos01/issues/333).

For a shared-host impairment curve, dispatch this workflow with
`series=curve`. It runs baseline, metro and degraded measurements on the
same three guests. The harness resolves all six peer routes and checks
they use the same interface before applying the existing profiles. Each
profile has a separate criteria report. The artifact and job summary
retain completed measurements, including measured threshold failures.
Use the isolated provider fixtures for the cross-provider and NAT verdict.

### KubeSpan transport control

The **KubeSpan pod network** workflow runs three Talos QEMU guests with local
discovery on the runner bridge and the module's Cilium VXLAN install settings.
For an IPv4 fixture, deploy the `kubespan-host.yaml.tmpl` observer DaemonSet
with the `kubespan-observer` image target and add `--verify-kubespan` to the
pod-network command. The observers need NET_ADMIN to read WireGuard public
peer fields and NET_RAW to match a single synthetic pod echo on the KubeSpan
interface. The report retains measurements, member ordinals, per-peer byte deltas,
and each source and destination host’s fragment-counter change over its
individual throughput interval. It checks the peer's allowed IPs, handshakes, the marked Talos
route and VXLAN's inner and outer addresses before timing each direction.
The hosted bridge exercises single-host transport. Cross-provider paths,
real NAT and the ADR's deployment-shaped etcd decision require separate runs.


On the same KubeSpan fixture, `run.py --fabric kubespan --profile baseline
--verify-kubespan` uses the ordinary etcd load and disk probes. It matches the
three advertised etcd member IDs and TLS peer endpoints to the guest observers,
then checks the expected WireGuard peer and an outgoing TCP packet on that peer
connection in all six directions before, during, and after the write window.
The report records completed observation rounds and the measured etcd verdict.
