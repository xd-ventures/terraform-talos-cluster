#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

set -euo pipefail

kubectl -n kube-system rollout status deployment/coredns --timeout=3m
expected=$(kubectl -n default get service kubernetes -o jsonpath='{.spec.clusterIP}')
[[ -n "$expected" && "$expected" != None ]]
pod=$(kubectl -n default create -o name -f - <<'POD'
apiVersion: v1
kind: Pod
metadata:
  generateName: e2e-dns-
spec:
  restartPolicy: Never
  activeDeadlineSeconds: 100
  automountServiceAccountToken: false
  securityContext:
    runAsNonRoot: true
    runAsUser: 65532
    seccompProfile:
      type: RuntimeDefault
  containers:
    - name: dns-test
      image: docker.io/library/busybox:1.37.0@sha256:a7dbc319b1438115a207e11930dc4bb3e643dcb3ec0bdd694bb36cd8fad289ec
      command:
        - sh
        - -ec
        - |
          for attempt in 1 2 3 4 5 6 7 8 9 10; do
            if nslookup -type=A kubernetes.default.svc.cluster.local.; then exit 0; fi
            sleep 2
          done
          exit 1
      securityContext:
        allowPrivilegeEscalation: false
        readOnlyRootFilesystem: true
        capabilities:
          drop: [ALL]
POD
)
trap 'kubectl -n default delete "$pod" --ignore-not-found --wait=false >/dev/null' EXIT
terminated='{.status.containerStatuses[0].state.terminated.reason}'
kubectl -n default wait --for="jsonpath=$terminated" "$pod" --timeout=2m >/dev/null
[[ "$(kubectl -n default get "$pod" -o jsonpath='{.status.containerStatuses[0].state.terminated.exitCode}')" == 0 ]]
kubectl -n default logs "$pod" | awk -v expected="$expected" '$NF == expected {found=1} END {exit !found}'
echo "Pod DNS resolved the Kubernetes service to its ClusterIP"
