# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

"""Check Cilium's admitted Pod settings and running Linux capabilities."""
import json


# Bit numbers from the Linux capability ABI. Talos supplies the kernel modules.
AGENT_BITS = {
    "CHOWN": 0, "DAC_OVERRIDE": 1, "FOWNER": 3, "KILL": 5, "SETGID": 6,
    "SETUID": 7, "NET_ADMIN": 12, "NET_RAW": 13, "IPC_LOCK": 14,
    "SYS_ADMIN": 21, "SYS_RESOURCE": 24,
}
CLEAN_CAPABILITIES = {"NET_ADMIN", "SYS_ADMIN", "SYS_RESOURCE"}


def named(containers, name):
    matches = [container for container in containers if container["name"] == name]
    if len(matches) != 1:
        raise ValueError("unexpected Cilium container inventory")
    return matches[0]


def check_context(container, allowed):
    context = container.get("securityContext", {})
    caps = context.get("capabilities", {})
    if context.get("privileged", False) or set(caps.get("drop", [])) != {"ALL"} or set(caps.get("add", [])) != allowed:
        raise ValueError("unexpected Cilium container capability configuration")


def check_process(status):
    masks = {}
    for line in status.splitlines():
        key, _, value = line.partition(":")
        if key in {"CapEff", "CapBnd"}:
            masks[key] = int(value.strip(), 16)
    allowed = sum(1 << bit for bit in AGENT_BITS.values())
    if set(masks) != {"CapEff", "CapBnd"} or any(mask & ~allowed for mask in masks.values()):
        raise ValueError("unexpected running Cilium capability mask")


def check_fixture(execute, nodes):
    raw = execute("Cilium Pod capability inventory", [
        "kubectl", "-n", "kube-system", "get", "pods", "-l", "k8s-app=cilium", "-o", "json",
    ], capture=True)
    pods = [pod for pod in json.loads(raw)["items"] if not pod["metadata"].get("deletionTimestamp")]
    if len(pods) != len(nodes) or {pod["spec"]["nodeName"] for pod in pods} != nodes:
        raise ValueError("expected one Cilium Pod per fixture node")
    for pod in pods:
        spec, status = pod["spec"], pod["status"]
        check_context(named(spec["containers"], "cilium-agent"), set(AGENT_BITS))
        check_context(named(spec["initContainers"], "clean-cilium-state"), CLEAN_CAPABILITIES)
        agent = named(status["containerStatuses"], "cilium-agent")
        init = named(status["initContainerStatuses"], "clean-cilium-state")
        if not agent.get("ready") or init.get("state", {}).get("terminated", {}).get("exitCode") != 0:
            raise ValueError("Cilium cleanup init or agent did not become healthy")
        proc = execute("Cilium agent process capability read", [
            "kubectl", "-n", "kube-system", "exec", pod["metadata"]["name"],
            "-c", "cilium-agent", "--", "cat", "/proc/1/status",
        ], capture=True)
        check_process(proc)
    print(f"Passed Cilium capability checks on {len(nodes)} fixture nodes", flush=True)
