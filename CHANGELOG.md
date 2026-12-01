# Changelog

All notable changes to this module are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/); versions follow
[semver](https://semver.org/) (0.x: breaking changes bump MINOR).

Releases are signed manual tags; this file is updated by an automation PR
per release (never by direct push).

## [Unreleased]

- Use the published multi-platform Cilium bootstrap image, select fresh install or upgrade from Helm release records and revoke the temporary installer identity after successful or failed Jobs. The image change preserves the configured chart version and existing datapath options.

- Add single-node and three-control-plane Public Cloud fixtures with ephemeral Tailscale keys and a reviewed tailnet policy.

- Add the OVH Public Cloud node adapter and versioned Glance image preparation.

## [0.1.0] - 2026-12-01

Initial pre-1.0 release for the OVH consumer state migration. The public root composes a provider-independent Talos core with node adapters. The bare-metal example and its OpenStack counterparts use explicit node identity and installation generations. Core machine configuration was compared with the applied single-node consumer configuration using the real Talos provider. Paid fixture acceptance and persistent HA remain tracked separately.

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

[Unreleased]: https://github.com/xd-ventures/terraform-talos-cluster/compare/v0.1.0...main
[0.1.0]: https://github.com/xd-ventures/terraform-talos-cluster/releases/tag/v0.1.0
