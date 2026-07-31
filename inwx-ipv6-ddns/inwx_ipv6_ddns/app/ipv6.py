"""Detection of the host's current global IPv6 address.

The address is primarily read locally via `ip -6 addr` (requires `host_network` in the
add-on, or `network_mode: host` for the standalone container). This yields the *stable*
global address of the interface - in contrast to an external echo service, which would
return the temporary address when privacy extensions are enabled. An external service is
only an optional fallback.
"""
from __future__ import annotations

import ipaddress
import logging
import re
import subprocess
import urllib.error
import urllib.request
from typing import Optional

log = logging.getLogger("inwx-ddns.ipv6")

# One "ip -o -6 addr" entry: ... inet6 <addr>/<plen> scope global <flags...>
_LINE_RE = re.compile(
    r"\binet6\s+(?P<addr>[0-9a-fA-F:]+)/\d+\s+scope\s+global(?P<flags>[^\\]*)"
)
_IPV6_TOKEN_RE = re.compile(r"[0-9a-fA-F:]*:[0-9a-fA-F:]+")


def _is_global_unicast(addr: str) -> bool:
    try:
        return ipaddress.IPv6Address(addr).is_global
    except ValueError:
        return False


def detect_local(interface: str = "", exclude_temporary: bool = True,
                 address_filter: str = "") -> Optional[str]:
    cmd = ["ip", "-o", "-6", "addr", "show"]
    if interface:
        cmd += ["dev", interface]
    cmd += ["scope", "global"]
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=10, check=False)
    except (FileNotFoundError, OSError, subprocess.SubprocessError) as err:
        log.debug("ip command not available: %s", err)
        return None

    candidates: list[str] = []
    for line in out.stdout.splitlines():
        m = _LINE_RE.search(line)
        if not m:
            continue
        flags = m.group("flags")
        if "deprecated" in flags:
            continue
        if exclude_temporary and "temporary" in flags:
            continue
        addr = m.group("addr")
        if _is_global_unicast(addr):
            candidates.append(addr)

    if address_filter and candidates:
        try:
            rx = re.compile(address_filter)
            filtered = [a for a in candidates if rx.search(a)]
            candidates = filtered or candidates
        except re.error as err:
            log.warning("Invalid address_filter (%r): %s", address_filter, err)

    return candidates[0] if candidates else None


def detect_external(url: str) -> Optional[str]:
    if not url:
        return None
    try:
        with urllib.request.urlopen(url, timeout=10) as resp:
            text = resp.read().decode("utf-8", "ignore").strip()
    except (urllib.error.URLError, OSError, ValueError) as err:
        log.warning("External IPv6 service failed (%s): %s", url, err)
        return None

    match = _IPV6_TOKEN_RE.search(text)
    addr = match.group(0) if match else text
    if _is_global_unicast(addr):
        return addr
    log.warning("External service did not return a global IPv6: %r", text)
    return None


def detect(interface: str = "", exclude_temporary: bool = True,
           address_filter: str = "", external_url: str = "") -> Optional[str]:
    addr = detect_local(interface, exclude_temporary, address_filter)
    if addr:
        log.debug("Local global IPv6 found: %s", addr)
        return addr
    addr = detect_external(external_url)
    if addr:
        log.debug("External global IPv6 found: %s", addr)
    return addr
