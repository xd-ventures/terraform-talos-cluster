# SPDX-License-Identifier: Apache-2.0
# Copyright Maciej Sawicki

"""Verify all six directions on a disposable three-member Tailscale fabric."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from ipaddress import ip_address
import json
from threading import Event
from urllib.parse import urlencode, urlsplit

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
            raise ValueError("Expected one advertised peer endpoint per unique member")
        url = urlsplit(urls[0])
        if url.scheme != "https" or not url.hostname:
            raise ValueError("Expected a TLS peer endpoint")
        try:
            address = str(ip_address(url.hostname))
        except ValueError:
            raise ValueError("Expected a literal Tailscale address in the advertised etcd peer endpoint") from None
        by_id[member["ID"]] = address
        seen.add(address)
    if len(identities) != 3 or len(by_id) != 3 or len(seen) != 3:
        raise ValueError("Expected three distinct etcd peer addresses")

    result = {}
    for pod, (member, status) in identities.items():
        address = by_id.get(member)
        own = status.get("Self") or {}
        if status.get("BackendState") != "Running" or address not in (own.get("TailscaleIPs") or []):
            raise ValueError("An etcd member advertises a peer address outside its local Tailscale identity")
        result[pod] = address
    if set(result.values()) != seen:
        raise ValueError("Etcd identities do not match all three benchmark nodes")
    return result


def direct(result, address):
    return bool(result.get("Endpoint") and not result.get("Err")
                and not result.get("DERPRegionID") and not result.get("PeerRelay")
                and address in (result.get("IP"), result.get("NodeIP")))


def local_api(fixture, pod, endpoint, method="GET"):
    data = fixture.execute(pod, "curl", "--max-time", "8", "--fail", "--silent",
                           "--unix-socket", SOCKET, "--request", method, API + endpoint, timeout=15)
    return json.loads(data)


@contextmanager
def observe_paths(fixture, members, initial):
    identities = {
        pod: (status[1], local_api(fixture, pod, "/status?peers=false"))
        for pod, status in zip(fixture.pods, initial, strict=True)
    }
    addresses = member_addresses(identities, members)
    def sample_from(pod):
        for other, address in addresses.items():
            if other == pod:
                continue
            query = urlencode({"ip": address, "type": "disco"})
            if not direct(local_api(fixture, pod, "/ping?" + query, "POST"), address):
                raise ValueError("A Tailscale control-plane pair used a relay or failed to prove a direct path")

    with sample_throughout_load(lambda: fixture.each(sample_from), SAMPLE_INTERVAL) as report:
        yield report


@contextmanager
def sample_throughout_load(observe, interval):
    """Require every observation before, periodically during, and after the write window."""
    report = {"directions": 6, "sample_rounds": 0}
    stop = Event()

    def sample():
        observe()
        report["sample_rounds"] += 1

    def during_load():
        while not stop.wait(interval):
            sample()

    sample()
    with ThreadPoolExecutor(max_workers=1) as pool:
        ongoing = pool.submit(during_load)
        try:
            yield report
        finally:
            stop.set()
            ongoing.result()
    sample()
