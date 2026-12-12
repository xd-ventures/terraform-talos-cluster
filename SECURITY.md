# Security Policy

## Reporting a vulnerability

Please report vulnerabilities **privately** via
[GitHub Security Advisories](https://github.com/xd-ventures/terraform-talos-cluster/security/advisories/new)
— do not open a public issue. You should receive a response within 7 days.

## Supported versions

Pre-1.0.0: only the **latest MINOR** line receives fixes. From v1.0.0, a
version-support statement (supported MAJOR lines, OpenTofu/Terraform core
range, Talos/Kubernetes compatibility matrix) is published in SUPPORT.md.

## Supply-chain posture

The default GitHub Actions token is read-only. Workflows request write access in the jobs that publish release artifacts, report failures or upload security results. Private vulnerability reporting, secret scanning and push protection are enabled on this repository. Open a private advisory with the affected module tag, impact and a minimal sanitized reproduction. Keep deployment credentials and OpenTofu state in the operator's own backend.

CodeQL analyzes Python and Actions workflows. OpenSSF Scorecard assesses the public repository and publishes its own results. Critical IaC misconfigurations fail the Trivy merge check. Dependabot alerts and Renovate track dependencies. [CodeQL runs](https://github.com/xd-ventures/terraform-talos-cluster/actions/workflows/codeql.yml) · [Scorecard results](https://scorecard.dev/viewer/?uri=github.com/xd-ventures/terraform-talos-cluster)

- Releases are **signed, manually-created tags**; a `v*` tag ruleset blocks
  tag updates and deletions (immutable releases).
- Pin each Git source to the same reviewed signed tag. Update the pins together in a pull request and inspect the resulting plan.
- CI runs without cloud credentials; paid e2e is maintainer-gated in a
  reviewer-protected environment. `pull_request_target` is banned.
- The `repo.cdx.json` CycloneDX
  file lists repository packages recognized by Trivy. The
  `cilium-installer-linux-{amd64,arm64}.cdx.json` files inventory the two
  native images selected by the module's digest-pinned default.
- `declarations.json` lists each OpenTofu provider requirement with its module
  path, local name, source and declared version constraint. An omitted source
  uses OpenTofu’s default `hashicorp/<local_name>` address. Each consumer's
  lockfile records its resolved versions. The same inventory records workflow
  and action-metadata `uses` references and pre-commit hook revisions and
  additional dependencies. Local actions and hooks belong to the recorded
  source commit. These assets apply to releases cut from revisions containing
  the corresponding inventory workflows.

## Repository protections

The default branch requires a pull request, resolved review threads, verified commit signatures and three GitHub Actions checks. The release tag rules restrict creation to repository administrators and protect published tags from updates and deletion. The admin script installs missing rulesets by name. Use the effective branch rules to verify the live settings. [Merge check definitions](.github/rulesets/merge-checks.json) · [Ruleset setup](scripts/provision-rulesets.sh)

```sh
gh api repos/xd-ventures/terraform-talos-cluster/rules/branches/main
gh api repos/xd-ventures/terraform-talos-cluster/actions/permissions/workflow
```

External Actions references are pinned to full commit SHAs. When changing the pre-commit or Trivy release archive, update its version and SHA-256 together using the upstream release digest. Both the IaC gate and the SBOM job use the same Trivy installer.

## Provisioning and rotating fixture credentials

Use the dedicated e2e Public Cloud project created during the OpenStack
boot spike. The e2e runner has its own cloud user, state bucket, and tailnet.
Keep their identifiers and credentials in the module repository's **e2e
environment secrets**. Use the names OVH_APPLICATION_KEY, OVH_APPLICATION_SECRET, OVH_CONSUMER_KEY,
OS_AUTH_URL, OS_PROJECT_ID, OS_USERNAME, OS_PASSWORD, E2E_STATE_BUCKET,
AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY, TAILSCALE_OAUTH_CLIENT_ID and
TAILSCALE_OAUTH_CLIENT_SECRET.

1. In the e2e project, create a cloud user with compute, network, image and
   object-storage permissions for the fixture resources. Create the private
   state bucket and both the S3 access key and secret under this user.
   Rotate the key pair under the same user so existing objects stay readable.
   Confirm that the replacement can read a test state object, acquire and
   release its lock, and delete it before revoking the old key.
2. Authorize the OVH application/consumer key for the specific e2e project
   paths used by provisioning. At issuance and **every rotation**, inspect the
   credential's full access-rule list. The accepted project routes are
   `/cloud/project/{e2e-id}` and `/cloud/project/{e2e-id}/*`; restrict verbs
   to those required. Reject broad project or `/dedicated/*` grants.
   From a private workstation verify an allowed read in that project and
   verify that a read of `/dedicated/server` is denied. Record the date and
   result in the private credential inventory. Never test a destructive verb.
3. Create a separate e2e tailnet and scoped OAuth clients for fixture-node
   and runner tags. Only the e2e identity administrator can authorize those
   tags and the reviewed grants. Revoke the replaced client after a fixture
   run validates connectivity and cleanup.
4. The GitHub environment requires the module CODEOWNER to review deployments
   and permits the `main` branch and `v*` tags. The sole maintainer can approve
   their own dispatch. Environment secrets are released after review.
   A label on a pull request grants no secret access under this policy.
   Review the exact ref before approving a run.
5. Before enabling paid runs, validate a dry-run workflow dispatched from
   main. Confirm that it waits for deployment review, then passes after
   approval. A main dispatch checks both environments independently. The
   fixture job uses the cloud user and the cleanup job uses its project-bound
   application credential. Each reports all missing settings by name and
   checks the budget before querying OpenStack inventory, the fixture bucket,
   tailnet inventory and current billing. The preflight uses inventory-only
   mode. The runner join credentials and tailnet DNS label are checked for
   presence. Fork pull requests skip both jobs.

The [fixture preflight](.github/workflows/e2e-preflight.yml) checks the required settings and performs read-only inventory calls. The [fixture guide](scripts/e2e/README.md) explains how to verify teardown and cost limits.

The paid workflow also requires OS_REGION_NAME, OVH_ENDPOINT, AWS_REGION,
AWS_ENDPOINT_URL_S3, TAILNET_DNS_LABEL and the tag:e2e-ci credentials
TAILSCALE_CI_CLIENT_ID and TAILSCALE_CI_CLIENT_SECRET as environment secrets.
Set E2E_BUDGET_LIMIT and E2E_BUDGET_CURRENCY for both e2e environments.
After checking the dedicated cleanup grants, set the repository variable
E2E_CLEANUP_ENABLED to true and verify a main-branch sweep. Set E2E_ENABLED
to true after the paid identity passes preflight. Clearing E2E_ENABLED stops
new fixtures while the hourly sweeper continues to remove expired ones. The
run-e2e label requires maintainer authorization, a same-repo pull request
and environment approval. The PR workflow has no secrets, checkout or artifacts.
A default-branch workflow queries GitHub for the triggering actor, PR head and
label history. It records the immutable commit and label event before deployment
review, then rechecks both using trusted code after approval. Review that exact
commit (including its executable scripts) in the deployment job link before
approving. A force push, changed label or retry of the original request requires
a new label application. Keep the environment policy at main and v* tags. The nightly upgrade
uses the reviewer-protected e2e environment.

The main-only e2e-cleanup environment runs the hourly expiry and billing
job without deployment review. Use separate credentials limited to reading
billing and inventory, deleting e2e compute/network/image resources, retiring
fixture devices, and listing/deleting objects in the fixture state prefix.
Grant its S3 identity explicit access to that prefix. This job has its own
concurrency group so waiting deployments cannot hold up expiry. Its default
six-hour TTL exceeds the two-hour lifetime of a running fixture.

For cleanup, use a project-bound OpenStack application credential with
access rules permitting inventory and deletes for the tagged fixture
resource classes. Put `OS_AUTH_URL`, `OS_REGION_NAME`, `OS_PROJECT_ID`,
`OS_APPLICATION_CREDENTIAL_ID` and `OS_APPLICATION_CREDENTIAL_SECRET` in
the `e2e-cleanup` environment. The job selects Keystone's
`v3applicationcredential` method and exposes the expected project ID to the
sweeper as `E2E_PROJECT_ID` so it can check the token's actual scope. The
protected fixture job uses its separate username and password.
Inspect the issued access rules before enabling the schedule. If the cloud
does not support creation-denying access rules
for that identity, keep the unattended job disabled until an equivalent
restriction is available. The read-only OVH billing key should grant only
GET on the dedicated project's usage endpoint. Scope the cleanup S3 key
to list and delete under the regional fixtures prefix and grant no state
writes. Limit device management to the separate fixture tailnet. Confirm
that the cleanup identity cannot access resources in the persistent project.
