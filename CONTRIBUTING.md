# Contributing

Use a bug report for unexpected behavior and a feature request to discuss a module or adapter change. Include the module tag and a minimal example with synthetic values. Security reports go directly to the maintainers through the private advisory form. [Issue templates](https://github.com/xd-ventures/terraform-talos-cluster/issues/new/choose) · [Security policy](SECURITY.md) · [Code of conduct](CODE_OF_CONDUCT.md)

## Development setup

Install OpenTofu 1.10 or later to exercise all examples, TFLint, terraform-docs 0.20.0, pre-commit and Git. The hooks also use Python, Go and the shell tooling listed in the hook configuration. Fork the repository, clone your fork and create a branch from the current upstream `main`.

```bash
pre-commit install
pre-commit run --all-files
tofu init -backend=false -input=false
tofu validate
tofu test
```

`terraform-docs` output is **injected** into each README between the
`TF_DOCS` markers by the pre-commit hook — never edit those sections by hand;
CI fails on drift.

## Commit format

```
<type>: <short summary in imperative mood>
```

Types: `feat:`, `fix:`, `docs:`, `refactor:`, `chore:`, `test:`.
GitHub verifies commit signatures on the default branch. Sign your commits with a GitHub-registered signing key or use the signed commits GitHub creates in its web editor. A DCO sign-off (`git commit -s`) is optional and serves a different purpose. [GitHub commit signing](https://docs.github.com/en/authentication/managing-commit-signature-verification/signing-commits)

## Pull requests

- Open a pull request against `main`, link the issue and describe what you tested. CODEOWNERS identifies the maintainer. Resolve review threads and check the required Pre-commit Checks, Plan-only tofu test and Trivy IaC Scan results.
- A PR that changes module inputs/outputs must regenerate the docs tables
  (the pre-commit hook does it) and note the change in `CHANGELOG.md` under
  `[Unreleased]`.
- **Breaking change** means, in consumer terms: anything that forces resource
  replacement or node reinstall on `tofu apply` of an otherwise-unchanged
  consumer configuration; plus variable renames/removals and default flips.
  Pre-1.0.0 these bump MINOR (semver 0.x); from v1.0.0, MAJOR.

## Testing & support tiers

The [support matrix](SUPPORT.md) identifies which examples are targets for protected OVH runs. To propose another configuration, contribute a working example, assertions and a cost-bounded teardown. Contributors can run the standard checks without cloud credentials. Maintainers authorize paid fixtures separately. [Testing guide](TESTING.md)

## Releases

Tags are semver, **signed, and created manually by a maintainer** — a `v*`
tag ruleset blocks updates and deletions, so releases are immutable.
Check the tag's verification status and the attached release inventories on the [releases page](https://github.com/xd-ventures/terraform-talos-cluster/releases). The [public release criteria](https://github.com/xd-ventures/terraform-talos-cluster/issues/84) track registry publication.
