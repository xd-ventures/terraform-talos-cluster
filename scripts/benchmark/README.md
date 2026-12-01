# Fabric benchmark

Run this on three disposable Talos control-plane nodes. Each member needs a local etcd endpoint at 127.0.0.1:2379 and a mounted etcd client identity. Each pair must actively exchange raft traffic. Use the same Talos version, disks, kernel settings and tool image digest across arms.

## Prepare a fixture

Build this directory as a container image, publish it in the e2e registry and record its digest. The runner needs an explicitly selected e2e kubeconfig context. The fixture owner creates a dedicated namespace with `ephemeral-fixture=true` and privileged Pod Security Admission. The helper uses host networking, NET_ADMIN and read-only mounts of just the etcd CA certificate and client keypair. Access to these pods grants control over fixture etcd. Restrict namespace access to the gated fixture runner and destroy the fixture after the experiment.

```bash
kubectl --context "$E2E_CONTEXT" create namespace fabric-benchmark
kubectl --context "$E2E_CONTEXT" label namespace fabric-benchmark \
  ephemeral-fixture=true pod-security.kubernetes.io/enforce=privileged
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

Each report gives the worst per-peer and per-member classic-histogram p99 from deltas across a 30,000-write, 100 writes/s load window. Idle or missing peers, changed membership, a process restart and unsupported histograms fail the run. Success requires WAL fsync p99 below 10 ms, backend commit below 25 ms, peer RTT below 50 ms, stable leadership, zero failed proposals and a passing small etcdctl performance test. fio measures the disk independently. Retain reports for failed profiles as well. Test metric calculations with `python3 -m unittest discover` from this directory.

Select the actual arm with `--fabric` using `tailscale-tun`, `tailscale-netstack`, `kubespan` or `private-network`. The two Tailscale arms require each etcd member's advertised peer address to belong to the local Tailscale identity. The helpers send discovery pings in all six directions before and after the write window, and repeat every ten seconds during the load. A relayed or unanswered sample fails the run. The report includes the number of complete rounds and omits member addresses and peer names. A passing run records sampled paths for that fixture and interval.

For the fabric decision, add the cross-provider/region topology with NAT and the pod-to-pod iperf, MTU and fragmentation measurements. A passing etcd report is one input to the full cross-provider/NAT comparison. [Fabric decision and required arms](https://github.com/xd-ventures/tf-xd-venture-talos01/issues/333)
