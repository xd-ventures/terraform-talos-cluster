# Cilium bootstrap image

The Talos install and cleanup Jobs share a container. Its Alpine shell runs the installation script with the upstream Cilium CLI, and kubectl checks Job completion and removes the temporary cluster-admin binding. The image defaults to uid and gid 65532 with a writable home under `/tmp`. The chart version and datapath settings come from the Talos module.

The Dockerfile copies the CLI and kubectl binaries from their official digest-pinned images. Renovate follows the CLI, Alpine and kubectl patch/digest updates. When the supported Kubernetes minor changes, review the kubectl minor in the same dependency update.

PR CI builds on native amd64 and arm64 hosts and runs the actual bootstrap and cleanup Jobs twice in a disposable kind cluster. The first run creates a Helm release. The second runs the existing-release upgrade path. Both check the chart version, Helm revision and cleanup of the temporary privileges. An admission rule keeps the test cluster's CNI in place. The fixture checks the signed consumer template and an updated module template if they differ.

After a successful main build, the publisher uploads the tested images to `ghcr.io/xd-ventures/talos-cilium-installer:1`. Before pinning a release, verify an anonymous pull of the multi-platform digest. Consumers use `repo:tag@sha256:<index-digest>` so amd64 and arm64 can resolve their respective manifests. Refer to the consumer issue for the rollout checks. [Consumer rollout](https://github.com/xd-ventures/tf-xd-venture-talos01/issues/501)
