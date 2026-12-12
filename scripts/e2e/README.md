# Paid fixture runs

Use the module's protected e2e environment and scoped credentials. Review
and apply the dedicated tailnet policy first. The runner must be joined
under `tag:e2e-ci` and have OpenTofu, kubectl, cilium and the pinned
talosctl installed. Provide the e2e S3 backend settings file in
`E2E_BACKEND_CONFIG`, the provider environment credentials and
`TF_VAR_tailnet_dns_label`. Use a private backend file and keep plans,
raw subprocess logs and kubeconfigs out of artifacts. The runner selects
a fresh state key and enforces native locking.

Run **one fixture at a time**, under a two-hour job timeout. The paid job
records its start before setup. Both examples and all upgrade phases use
that clock, reserving 25 minutes for destruction, separate time for graceful
process shutdown, and two minutes for runner overhead. On a timeout, the runner interrupts OpenTofu and waits for it to
save partial state and release the native S3 lock before starting destroy.
An unresponsive process gets 45 seconds before forced termination. The
hourly sweep covers a killed runner. A standalone invocation starts its own
clock.

```sh
python3 scripts/e2e/run.py single-node-publiccloud
python3 scripts/e2e/run.py ha-3cp-publiccloud
```

A different key and resource tag are assigned to each invocation.
The command checks the expected node count, all Ready conditions, Talos
cluster health and Cilium status. On every expected fixture node it checks
that the admitted agent and cleanup init container drop all default
capabilities, add only the sets prescribed for Talos, and run unprivileged.
It verifies successful init completion and reads the running agent's effective
and bounding capability masks. The runner logs only the completed check and
node count. A new unprivileged Pod must resolve the Kubernetes service to
its actual ClusterIP. The runner deletes the probe after each check. It
reads each node’s applied Talos firewall
rules and the Neutron groups attached to its public port. Both Tailscale
fixtures require matching dual-stack UDP 41641 exposure and role-scoped
mesh traffic inside the encrypted fabric. It destroys after success or failure.
The command emits only step status and timings. To exercise a staged
upgrade, use the same command with `--from-version` and `--upgrade-to`.
The same health checks run on the initial installation, after enabling
upgrade mode, after the version change and after the schematic change.
A failed check stops the matrix and the runner attempts teardown.

## Independent cleanup and budget checks

Serialize paid runs and serialize sweeps in a separate concurrency group.
Schedule the main-only cleanup environment at least hourly. The TTL defaults to six hours. A killed
runner may omit teardown, including a partial apply that never saved state.
The sweeper enumerates actual resources in the dedicated regional OpenStack
project and matches both the e2e ownership tag and the timestamped fixture
tag. Run it in every fixture region. Inspect totals first, then use the
same command with `--apply` to remove expired resources. An incomplete
cloud deletion leaves state objects for the next sweep.

```sh
python3 scripts/e2e/sweep.py
python3 scripts/e2e/sweep.py --apply
```

Install the Python dependencies from `requirements.txt` in this directory.
Provide `AWS_ENDPOINT_URL_S3`, `AWS_REGION`, `E2E_STATE_BUCKET` and
the project, OVH and Tailscale OAuth credentials described in SECURITY.md.
For a manual sweep with the restricted application credential, export
`OS_AUTH_TYPE=v3applicationcredential`, `OS_APPLICATION_CREDENTIAL_ID`,
`OS_APPLICATION_CREDENTIAL_SECRET`, `OS_AUTH_URL` and `OS_REGION_NAME`.
Use `E2E_PROJECT_ID` for the expected project and unset `OS_PROJECT_ID` and
`OS_PROJECT_NAME`. Keystone derives the token scope from the application
credential. The sweeper checks that scope before listing or deleting resources.
Set a finite, positive monthly amount in `E2E_BUDGET_LIMIT` and its billing
currency in `E2E_BUDGET_CURRENCY`. After any requested cleanup, the gate
requires a finite, nonnegative billed total in that currency. It exits
unsuccessfully on an API failure, when usage reaches the threshold, or when more
than six tagged nodes exist. After deleting expired devices the sweep reads
the inventory again for that alarm. Before initializing each fixture, the
runner checks current billing and requires room for its one or three new nodes
within the same limit. A failed hourly check opens or updates the
module issue **Hourly e2e sweep failed**. Billing alarms depend on ingestion delay. Retain immutable
state versions through the bucket's lifecycle policy.

Cost per run equals the regional VM rate times charged instance-hours
for the selected fixture, plus Glance storage for its image and S3 traffic.
Record elapsed time, the billing period and the OVH usage delta across a real run
in the [release record](https://github.com/xd-ventures/terraform-talos-cluster/issues/84). The project is isolated so other
fixtures can stay idle during that measurement.

The three-member run also samples etcd on each control plane for 60 seconds
through the loopback metrics listener. It requires a stable voting set,
leader and raft term from `talosctl etcd status`. Each member must meet the
same WAL fsync, backend commit, peer RTT, leader-change and failed-proposal
criteria used by the fabric benchmark. Missing series and counter resets
fail the check.

A failed scheduled upgrade opens the module issue **Nightly Talos upgrade failed**. Each schedule maintains its own issue. A selector failure is reported against the schedule that triggered it. Later failures add one link per run, including across reruns. Maintainers can close a resolved issue. The next failure reopens it. The reporting job runs on the default branch with issue-writing permission and receives no fixture credentials.

The **Talos Cilium runtime** workflow also boots a disposable metal-image QEMU
guest. It renders the module's Cilium install Job and checks the admitted
containers, PID 1 masks, and DNS using a real Pod. This supplies a repeatable
Talos control when isolated OVH access is unavailable. Use the protected
Public Cloud workflow to verify the OpenStack image and provider network.
