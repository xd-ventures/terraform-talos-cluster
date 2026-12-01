#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

set -euo pipefail
: "${RUNNER_TEMP:?This fixture requires a disposable runner}"
fixture_dir="$RUNNER_TEMP/talos-host"
talosctl="$fixture_dir/talosctl"
state="$fixture_dir/state"
name=talos-ci
export KUBECONFIG="$fixture_dir/kubeconfig"

case "${1:-}" in
  create)
    shift
    umask 077
    sudo env KUBECONFIG="$KUBECONFIG" "$talosctl" cluster create qemu \
      --name "$name" --state "$state" --presets disk-image --kubernetes-version 1.36.2 \
      --controlplanes 3 --cidr 10.5.0.0/24 --cpus-controlplanes 2 --disks virtio:10GiB \
      --talosconfig-destination "$fixture_dir/talosconfig" "$@"
    sudo chown "$(id -u):$(id -g)" "$KUBECONFIG" "$fixture_dir/talosconfig"
    kubectl wait nodes --all --for=condition=Ready --timeout=3m
    ;;
  destroy)
    if sudo test -d "$state/$name"; then
      sudo "$talosctl" cluster destroy --state "$state" --name "$name"
    fi
    if sudo test -d "$state/$name" || sudo pgrep -f "[q]emu-system-.*$state/$name/" >/dev/null ||
        ip -j address show | jq -e 'any(.[].addr_info[]; .local == "10.5.0.1")' >/dev/null; then
      echo "Fixture resources still exist" >&2
      exit 1
    fi
    if [[ -d "$fixture_dir" ]]; then sudo find "$fixture_dir" -depth -delete; fi
    echo "Verified removal of guest processes, private bridge and fixture state."
    ;;
  *) exit 2 ;;
esac
