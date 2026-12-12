# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

"""Verify all six directions on a disposable three-member Tailscale fabric."""

from ipaddress import ip_address
import json
from urllib.parse import urlencode, urlsplit

from observations import BenchmarkError, capture, required, sample_throughout_load

SOCKET = "/run/fixture-tailscaled.sock"
API = "http://local-tailscaled.sock/localapi/v0"
SAMPLE_INTERVAL = 10


def member_addresses(identities, members):
    """Match each helper to the address advertised for its local etcd member."""
    by_id = {}
    seen = set()
    for member in members:
        urls = member.get("peerURLs") or []
        if len(urls) != 1 or member["ID"] in by_id:
            raise BenchmarkError("Expected one advertised peer endpoint per unique member")
        url = urlsplit(urls[0])
        if url.scheme != "https" or not url.hostname:
            raise BenchmarkError("Expected a TLS peer endpoint")
        try:
            address = str(ip_address(url.hostname))
        except ValueError:
            raise BenchmarkError("Expected a literal Tailscale address in the advertised etcd peer endpoint") from None
        by_id[member["ID"]] = address
        seen.add(address)
    if len(identities) != 3 or len(by_id) != 3 or len(seen) != 3:
        raise BenchmarkError("Expected three distinct etcd peer addresses")

    result = {}
    for pod, (member, status) in identities.items():
        address = by_id.get(member)
        own = status.get("Self") or {}
        if not isinstance(own, dict) or status.get("BackendState") != "Running" or address not in (own.get("TailscaleIPs") or []):
            raise BenchmarkError("An etcd member advertises a peer address outside its local Tailscale identity")
        result[pod] = address
    if set(result.values()) != seen:
        raise BenchmarkError("Etcd identities do not match all three benchmark nodes")
    return result


def path_failure(result, address):
    if result.get("DERPRegionID"):
        return {"reason": "derp_relay"}
    if result.get("PeerRelay"):
        return {"reason": "peer_relay"}
    if result.get("Err") or not result.get("Endpoint"):
        return {"reason": "unanswered"}
    if address not in (result.get("IP"), result.get("NodeIP")):
        return {"reason": "peer_mismatch"}
    return None


def direct(result, address):
    return path_failure(result, address) is None


def local_api(fixture, pod, endpoint, method="GET"):
    data = fixture.execute(pod, "curl", "--max-time", "8", "--fail", "--silent",
                           "--unix-socket", SOCKET, "--request", method, API + endpoint, timeout=15)
    result = json.loads(data)
    if not isinstance(result, dict):
        raise BenchmarkError("Expected a Tailscale LocalAPI object")
    return result


def observe_paths(fixture, members, initial, load_active=None):
    ordinals = {pod: number for number, pod in enumerate(fixture.pods, 1)}
    identities = {
        pod: (status[1], required(local_api, fixture, pod, "/status?peers=false",
                                  operation="tailscale_status", stage="setup", member=ordinals[pod]))
        for pod, status in zip(fixture.pods, initial, strict=True)
    }
    addresses = member_addresses(identities, members)

    def sample_from(pod):
        results = []
        for other, address in addresses.items():
            if other == pod:
                continue
            query = urlencode({"ip": address, "type": "disco"})
            reply, failure = capture(local_api, fixture, pod, "/ping?" + query, "POST")
            if failure is None:
                failure = path_failure(reply, address)
            results.append((ordinals[pod], ordinals[other], failure))
        return results

    def sample():
        return [result for source in fixture.each(sample_from) for result in source]

    return sample_throughout_load(sample, SAMPLE_INTERVAL, "tailscale_peer_probe", load_active)
