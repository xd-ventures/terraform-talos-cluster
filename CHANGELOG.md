# Changelog

All notable changes to this module are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/); versions follow
[semver](https://semver.org/) (0.x: breaking changes bump MINOR).

Releases are signed manual tags; this file is updated by an automation PR
per release (never by direct push).

## [Unreleased]

- Add a Vultr Cloud Compute adapter and single-node example with ISO boot, a reserved IPv4 and source-restricted Talos installation. The core exposes the class-specific ISO and installer references and sensitive Talos client configuration for API-based installation. [#86](https://github.com/xd-ventures/terraform-talos-cluster/issues/86)

### v0.1.1 release candidate

The reviewed runtime changes are confined to the Cilium bootstrap and cleanup Jobs and their default image. The Cilium chart version and datapath settings remain separate from this image pin. [Runtime source comparison](https://github.com/xd-ventures/terraform-talos-cluster/compare/v0.1.0...ee75a178cb5cc89aed2e19e9e48a9fb62a9b0f49)

- Bootstrap uses official Cilium CLI v0.20.3 and kubectl v1.36.7 in the published linux/amd64 and linux/arm64 installer. The default pins its OCI index at `sha256:354258000ba613b46844ced1902833fcc0033cfdea320b3ca290d0ef8bcf196a`. [Image build and publication](https://github.com/xd-ventures/terraform-talos-cluster/actions/runs/46642533694)
- The Job reads Helm release records before choosing install or upgrade. Cleanup revokes the temporary cluster-admin binding and removes its ServiceAccount after successful and failed installs. Both native builds and the previous toolbox were exercised against Kubernetes. A disposable Talos node also passed agent capability checks and resolved the Kubernetes Service from a workload Pod. [Installer tests](https://github.com/xd-ventures/terraform-talos-cluster/actions/runs/46646471492) · [Talos runtime test](https://github.com/xd-ventures/terraform-talos-cluster/actions/runs/46646471662)
- The release workflow generates separate CycloneDX inventories for both native installer images and the repository source. The verified runtime source is `ee75a178cb5cc89aed2e19e9e48a9fb62a9b0f49`. Each image inventory contains 308 components. [Source CI](https://github.com/xd-ventures/terraform-talos-cluster/actions/runs/46647287818) · [Source and image inventories](https://github.com/xd-ventures/terraform-talos-cluster/actions/runs/46647287667)

## [0.1.0] - 2026-12-01

Initial pre-1.0 release for the OVH consumer state migration. The public root composes a provider-independent Talos core with node adapters. The bare-metal example and its OpenStack counterparts use explicit node identity and installation generations. Core machine configuration was compared with the applied single-node consumer configuration using the real Talos provider. Paid fixture acceptance and persistent HA remain tracked separately.

### Added
- Single-node and three-control-plane Public Cloud fixtures with ephemeral Tailscale keys and a reviewed tailnet policy.
- OVH Public Cloud node adapter and versioned Glance image preparation.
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
