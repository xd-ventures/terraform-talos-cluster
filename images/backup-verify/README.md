# Backup verifier image

The single-node Talos consumer uses this image to download, decrypt and check
the latest etcd backup. The image includes the AWS CLI for path-style S3,
age for authenticated decryption, zstd for compressed snapshots and GNU
coreutils for timestamp parsing. The CronJob supplies the verification command
and a memory-backed /tmp. The image defaults to uid and gid 1000.

## Build, test and publish

From the repository root, an operator with package write access can run the
following commands on a Linux amd64 Docker host. Use a GHCR login scoped to
the organization package.

```bash
set -euo pipefail
image=ghcr.io/xd-ventures/talos-backup-verify:1
docker build --platform linux/amd64 --tag "$image" images/backup-verify
docker run --rm --read-only --tmpfs /tmp --cap-drop=ALL \
  --security-opt no-new-privileges "$image" sh -ec '
    test "$(id -u)" -eq 1000
    aws --version
    age --version
    zstd --version
    date -d 2026-07-01T04:30:00+00:00 +%s
    aws configure set default.s3.addressing_style path
    test -r "$HOME/.aws/config"
  '
docker push "$image"
```

Record the manifest digest from the push, enable public visibility on the
package, and verify an anonymous pull by digest. The consumer can then pin
`ghcr.io/xd-ventures/talos-backup-verify:1@sha256:<digest>` and enable the
restricted pod security context. Rebuild on base image and package updates.
