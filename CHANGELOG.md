# Changelog

All notable changes to this module are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/); versions follow
[semver](https://semver.org/) (0.x: breaking changes bump MINOR).

Releases are signed manual tags; this file is updated by an automation PR
per release (never by direct push).

## [Unreleased]

- Add single-node and three-control-plane Public Cloud fixtures with ephemeral Tailscale keys and a reviewed tailnet policy.

- Add the OVH Public Cloud node adapter and versioned Glance image preparation.

### Added
- Public root entry point composing the chosen adapters with the cluster core.
- Single-node state adoption for existing OVH BYOI and staged upgrade triggers, API overrides and consumer output continuity.
- Optional provider-qualified topology zones on OVH Public Cloud nodes.
- Talos core for per-node identity, role-specific config, firewall rules and staged image upgrades.
- OVH dedicated-server adapter with node-scoped reinstall triggers and config-drive delivery.
- Repository scaffold (#321, ADR-0016): layout (root composition module,
  `modules/talos-core`, `modules/node-ovh-baremetal`,
  `modules/node-ovh-publiccloud`, examples, tests), pre-commit quality gates
  (fmt, validate, tflint preset=all, terraform-docs inject, gitleaks,
  shellcheck, SPDX headers), credential-less CI (pre-commit + plan-only
  `tofu test`), SBOM workflow, Renovate config with the
  talos/kubernetes-version lockstep ignore, tag ruleset (immutable `v*`),
  community docs (CONTRIBUTING, SECURITY, CODE_OF_CONDUCT).

[Unreleased]: https://github.com/xd-ventures/terraform-talos-cluster/commits/main
