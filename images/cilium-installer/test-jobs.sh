#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

# Run only against the throwaway kind cluster created by the image workflow.
set -euo pipefail
image=${1:?pass the locally built image}
if [[ "$(kubectl config current-context)" != kind-cilium-installer-check ]]; then
  echo 'A dedicated kind-cilium-installer-check context is required.' >&2
  exit 1
fi
root=$(git rev-parse --show-toplevel)
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
kind load docker-image "$image" --name cilium-installer-check

# Keep kind's CNI installed. Test the actual Helm revisions and Job RBAC
# without scheduling a Talos-specific Cilium agent over the host's network.
kubectl apply -f - <<'YAML'
apiVersion: admissionregistration.k8s.io/v1
kind: ValidatingAdmissionPolicy
metadata:
  name: keep-kind-cni
spec:
  failurePolicy: Fail
  matchConstraints:
    resourceRules:
      - apiGroups: [""]
        apiVersions: ["v1"]
        operations: [CREATE]
        resources: [pods]
  matchConditions:
    - name: system-namespace
      expression: 'object.metadata.namespace == "kube-system"'
  validations:
    - expression: '!has(object.metadata.ownerReferences) || !object.metadata.ownerReferences.exists(o, o.kind == "DaemonSet" && o.name.startsWith("cilium"))'
      message: This fixture exercises the installer commands only.
---
apiVersion: admissionregistration.k8s.io/v1
kind: ValidatingAdmissionPolicyBinding
metadata:
  name: keep-kind-cni
spec:
  policyName: keep-kind-cni
  validationActions: [Deny]
YAML

cp "$root/modules/talos-core/templates/cilium-install-job.yaml.tftpl" "$work/current.tftpl"
chart=$(awk '/^variable "cilium_version" / {found=1} found && $1=="default" {gsub(/"/,"",$3); print $3; exit}' "$root/modules/talos-core/variables.tf")
[[ "$chart" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]]

tofu -chdir="$work" console <<HCL | tr -d '"' | base64 -d > "$work/jobs.yaml"
base64encode(templatefile("current.tftpl", { cilium_version = "$chart", cilium_cli_image = "$image", cilium_settings = [] }))
HCL
for revision in 1 2; do
  kubectl apply -f "$work/jobs.yaml"
  if ! kubectl -n kube-system wait --for=condition=complete job/cilium-install job/cilium-install-cleanup --timeout=4m; then
    kubectl -n kube-system logs job/cilium-install || true
    kubectl -n kube-system logs job/cilium-install-cleanup || true
    exit 1
  fi
  logs=$(kubectl -n kube-system logs job/cilium-install)
  if [[ "$revision" == 1 ]]; then
    grep -F 'Fresh install complete.' <<< "$logs"
  else
    grep -F 'Existing installation detected' <<< "$logs"
  fi
  kubectl -n kube-system get secret "sh.helm.release.v1.cilium.v$revision" -o jsonpath='{.metadata.labels.status}' | grep -Fx deployed
  kubectl -n kube-system get daemonset cilium -o jsonpath='{.spec.template.spec.containers[?(@.name=="cilium-agent")].image}' | grep -F ":v$chart@"
  kubectl -n kube-system logs job/cilium-install-cleanup
  kubectl wait --for=delete clusterrolebinding/cilium-install --timeout=45s
  kubectl -n kube-system wait --for=delete serviceaccount/cilium-install --timeout=45s
  kubectl -n kube-system delete job cilium-install cilium-install-cleanup --wait
done
# A terminally failed installer must release the same privileges.
tofu -chdir="$work" console <<'HCL' | tr -d '"' | base64 -d > "$work/resources.json"
base64encode(jsonencode({apiVersion="v1", kind="List", items=[for doc in split("\n---\n", file("jobs.yaml")) : yamldecode(doc) if can(regex("(?m)^apiVersion:", doc))]}))
HCL
python3 -c '
import json, sys
resources = json.load(sys.stdin)
job = next(obj for obj in resources["items"] if obj["kind"] == "Job" and obj["metadata"]["name"] == "cilium-install")
job["spec"]["backoffLimit"] = 0
job["spec"]["template"]["spec"]["restartPolicy"] = "Never"
job["spec"]["template"]["spec"]["containers"][0]["command"] = ["/bin/sh", "-ec", "exit 1"]
json.dump(resources, sys.stdout)
' < "$work/resources.json" | kubectl apply -f -
kubectl -n kube-system wait --for=condition=failed job/cilium-install --timeout=2m
kubectl -n kube-system wait --for=condition=complete job/cilium-install-cleanup --timeout=2m
kubectl wait --for=delete clusterrolebinding/cilium-install --timeout=45s
kubectl -n kube-system wait --for=delete serviceaccount/cilium-install --timeout=45s
