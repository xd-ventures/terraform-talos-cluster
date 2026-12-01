#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

set -euo pipefail
: "${RUNNER_TEMP:?This fixture requires a disposable runner}"
fixture_dir="$RUNNER_TEMP/benchmark-host"
talosctl="$fixture_dir/talosctl"
state="$fixture_dir/state"
name=talos-benchmark
gateway=10.5.0.1
registry=talos-benchmark-registry
export KUBECONFIG="$fixture_dir/kubeconfig"

case "${1:-}" in
  create)
    umask 077
    cat > "$fixture_dir/patch.yaml" <<PATCH
machine:
  registries:
    mirrors:
      bench.invalid:
        endpoints: ["http://$gateway:5000"]
cluster:
  allowSchedulingOnControlPlanes: true
PATCH
    sudo env KUBECONFIG="$KUBECONFIG" "$talosctl" cluster create qemu \
      --name "$name" --state "$state" --presets disk-image --talos-version v1.13.5 \
      --kubernetes-version 1.36.2 --controlplanes 3 --workers 0 --cidr 10.5.0.0/24 \
      --memory-controlplanes 3GiB --cpus-controlplanes 2 --disks virtio:10GiB \
      --talosconfig-destination "$fixture_dir/talosconfig" --config-patch "@$fixture_dir/patch.yaml"
    sudo chown "$(id -u):$(id -g)" "$KUBECONFIG" "$fixture_dir/talosconfig"
    kubectl wait nodes --all --for=condition=Ready --timeout=3m
    kubectl get nodes -l node-role.kubernetes.io/control-plane -o json | jq -e '.items | length == 3'
    docker run --detach --name "$registry" \
      --publish 127.0.0.1:5000:5000 --publish "$gateway:5000:5000" \
      registry:3.0.0@sha256:6c5666b861f3505b116bb9aa9b25175e71210414bd010d92035ff64018f9457e
    curl --fail --silent --show-error --retry 8 --retry-all-errors --retry-delay 1 --retry-max-time 25 \
      --max-time 2 http://127.0.0.1:5000/v2/ >/dev/null
    docker push localhost:5000/talos-benchmark:integration
    ref=$(docker image inspect localhost:5000/talos-benchmark:integration --format '{{index .RepoDigests 0}}')
    digest=${ref##*@}
    [[ "$digest" =~ ^sha256:[a-f0-9]{64}$ ]]
    kubectl create namespace fabric-benchmark
    kubectl label namespace fabric-benchmark ephemeral-fixture=true pod-security.kubernetes.io/enforce=privileged
    PATH="$fixture_dir:$PATH" TALOSCONFIG="$fixture_dir/talosconfig" \
      python3 scripts/benchmark/prepare_identity.py --context "$(kubectl config current-context)"
    sed "s|BENCH_IMAGE_DIGEST|bench.invalid/talos-benchmark@$digest|" scripts/benchmark/fixture.yaml.tmpl |
      kubectl apply -f -
    if ! kubectl -n fabric-benchmark rollout status ds/etcd-benchmark --timeout=4m; then
      kubectl -n fabric-benchmark get events --sort-by=.metadata.creationTimestamp
      exit 1
    fi
    ;;
  benchmark)
    context=$(kubectl config current-context)
    profiles=(baseline)
    interface_args=()
    if [[ "${BENCHMARK_SERIES:-baseline}" == curve ]]; then
      profiles+=(metro degraded)
      peer_device=$(python3 scripts/benchmark/hosted_interface.py "$context")
      interface_args=(--interface "$peer_device")
    fi
    for profile in "${profiles[@]}"; do
      report=benchmark-report.json
      if [[ "$profile" != baseline ]]; then report="benchmark-report-$profile.json"; fi
      candidate="$fixture_dir/candidate-report.json"
      result=0
      python3 scripts/benchmark/run.py --context "$context" --fabric private-network --profile "$profile" \
        "${interface_args[@]}" > "$candidate" || result=$?
      if jq -e 'has("workload_error")' "$candidate" >/dev/null; then
        jq -r '.workload_error' "$candidate" >&2
        exit 1
      fi
      # A slow shared runner can legitimately fail an ADR threshold. Require both the full
      # measurement and agreement between the one-command verdict and its exit code.
      jq -e --argjson result "$result" --arg profile "$profile" '
        .profile == $profile and .fabric == "private-network" and .window_seconds >= 295 and .write_requests_per_second > 0
        and (.fio_fdatasync_p99_ms | length == 3 and all(.[]; . > 0))
        and (.members | length == 3 and all(.[]; (.passed | type) == "boolean"
          and .etcd_disk_wal_fsync_duration_seconds_worst_p99_ms > 0
          and .etcd_disk_backend_commit_duration_seconds_worst_p99_ms > 0
          and .etcd_network_peer_round_trip_time_seconds_worst_p99_ms > 0))
        and (.leader_stable | type) == "boolean" and (.etcdctl_check_perf | type) == "boolean"
        and ((.passed == true and $result == 0) or (.passed == false and $result == 1))' "$candidate"
      mv "$candidate" "$report"
      {
        echo "### Shared-bridge Talos benchmark ($profile)"
        echo '~~~json'
        cat "$report"
        echo '~~~'
      } >> "$GITHUB_STEP_SUMMARY"
    done
    ;;
  destroy)
    if docker container inspect "$registry" >/dev/null 2>&1; then
      docker rm --force "$registry" >/dev/null
    fi
    if sudo test -d "$state/$name"; then
      sudo "$talosctl" cluster destroy --state "$state" --name "$name"
    fi
    if sudo test -d "$state/$name" || docker container inspect "$registry" >/dev/null 2>&1 ||
        sudo pgrep -f "[q]emu-system-.*$state/$name/" >/dev/null ||
        ip -j address show | jq -e --arg gateway "$gateway" 'any(.[].addr_info[]; .local == $gateway)' >/dev/null; then
      echo "Fixture resources still exist" >&2
      exit 1
    fi
    if [[ -d "$fixture_dir" ]]; then sudo find "$fixture_dir" -depth -delete; fi
    echo "Verified removal of the three guest processes, private bridge, fixture state and temporary registry."
    ;;
  *) exit 2 ;;
esac
