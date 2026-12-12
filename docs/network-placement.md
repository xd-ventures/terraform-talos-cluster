# Choosing sites for a Talos cluster

Measure the links that will carry etcd and Pod traffic before placing nodes in different sites. A passing run on three guests sharing one host establishes a control for the harness. Provider selection needs measurements from the proposed sites.

## Measure the network

Use three disposable Talos control planes with comparable disks and compute. For the Tailscale candidate, place a member behind real site NAT and verify direct paths in all six peer directions. Compare host TUN, userspace netstack, KubeSpan and a provider-private network. Record when a fabric cannot form a quorum or carry Pod traffic.

Run the same load for every profile. Compare worst-member disk latency, peer RTT, leader changes and failed proposals. For Cilium, measure the largest unfragmented Pod packet, throughput and changes in fragmentation counters in both directions. The harness documents commands, thresholds and teardown. [Fabric benchmark](../scripts/benchmark/README.md)

## Estimate monthly outbound cost

Use one row per source billing pool. Get the included traffic, overage price, rounding and reset date for the selected SKU. Assign each direction to the provider that charges for sending it. Include replica writes and rebuilds, etcd replication, container pulls, telemetry and recovery traffic. Cross-site replicas can send several copies of a single application write.

| Input | Example |
| --- | --- |
| Outbound application data | Two replicas each receive 5 TB per month. |
| Measured wire bytes per payload byte | At 1.08, the writer sends 10.8 TB. |
| Remaining allowance | An 8 TB allowance leaves 2.8 TB billable. |
| Incremental cost | At EUR 2 per TB, the two replicas add EUR 5.60 for that direction. |

These are illustrative prices. When using physical uplink counters, the measured bytes already include encapsulation. Count each billable interface once. Reconcile the total against the provider meter and compare the excess charge with the monthly compute saving.

For volume-based plans, alert at 80% of the allowance or when the trailing seven-day rate projects exhaustion before reset. For uncapped plans, compare projected spend with the compute saving. Add a rebuild scenario before choosing the final placement. Use the provider's contract to price bandwidth commitments or percentile billing.
