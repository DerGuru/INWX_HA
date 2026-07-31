"""Detection of the public IPv4 address (WAN) via an external echo service.

Unlike IPv6, the host behind NAT typically only has a private IPv4, but the A record
must point to the public WAN IPv4. That address can only be determined via an external
service whose domain should be reachable via IPv4 only (default: https://api.ipify.org),
so that on dual-stack hosts the IPv4 - and not accidentally an IPv6 - is returned.
"""
from __future__ import annotations

import ipaddress
import logging
import re
import urllib.error
import urllib.request
from typing import Optional

log = logging.getLogger("inwx-ddns.ipv4")

_IPV4_TOKEN_RE = re.compile(r"\d{1,3}(?:\.\d{1,3}){3}")


def _is_public(addr: str) -> bool:
    try:
        return ipaddress.IPv4Address(addr).is_global
    except ValueError:
        return False


def detect(external_url: str) -> Optional[str]:
    if not external_url:
        log.warning("No ipv4_external_url set - IPv4 cannot be determined.")
        return None
    try:
        with urllib.request.urlopen(external_url, timeout=10) as resp:
            text = resp.read().decode("utf-8", "ignore").strip()
    except (urllib.error.URLError, OSError, ValueError) as err:
        log.warning("IPv4 service failed (%s): %s", external_url, err)
        return None

    match = _IPV4_TOKEN_RE.search(text)
    addr = match.group(0) if match else text
    if _is_public(addr):
        log.debug("Public IPv4 found: %s", addr)
        return addr
    log.warning("Service did not return a public IPv4: %r", text)
    return None
