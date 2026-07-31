"""Thin wrapper around the INWX DomRobot client to maintain a single A/AAAA record."""
from __future__ import annotations

import logging

from INWX.Domrobot import ApiClient, ApiType

log = logging.getLogger("inwx-ddns.inwx")


class InwxError(RuntimeError):
    pass


def _check(result: dict, action: str) -> dict:
    if result.get("code") != 1000:
        raise InwxError(
            f"INWX {action} failed: code={result.get('code')} msg={result.get('msg')}"
        )
    return result


def sync_record(*, record_type: str, username: str, password: str, shared_secret: str,
                domain: str, name: str, content: str, ttl: int,
                create_if_missing: bool = True, use_ote: bool = False) -> str:
    """Ensure the <record_type> record <name> in <domain> points to <content>.

    record_type is "A" (IPv4) or "AAAA" (IPv6).
    Returns: "unchanged", "updated" or "created".
    """
    api_url = ApiClient.API_OTE_URL if use_ote else ApiClient.API_LIVE_URL
    api = ApiClient(api_url=api_url, api_type=ApiType.JSON_RPC, debug_mode=False)

    _check(api.login(username, password, shared_secret or None), "Login")
    try:
        info = _check(
            api.call_api("nameserver.info", {"domain": domain, "type": record_type}),
            "nameserver.info",
        )
        records = (info.get("resData") or {}).get("record") or []

        target = name.rstrip(".").lower()
        match = next(
            (r for r in records
             if r.get("type") == record_type
             and str(r.get("name", "")).rstrip(".").lower() == target),
            None,
        )

        if match:
            if str(match.get("content", "")).strip().lower() == content.lower():
                return "unchanged"
            _check(
                api.call_api("nameserver.updateRecord",
                             {"id": match["id"], "content": content, "ttl": ttl}),
                "nameserver.updateRecord",
            )
            return "updated"

        if not create_if_missing:
            raise InwxError(
                f"{record_type} record {name} does not exist and create_if_missing is disabled"
            )

        _check(
            api.call_api("nameserver.createRecord",
                         {"domain": domain, "type": record_type,
                          "name": name, "content": content, "ttl": ttl}),
            "nameserver.createRecord",
        )
        return "created"
    finally:
        try:
            api.logout()
        except Exception as err:  # noqa: BLE001 - a logout failure must not break the flow
            log.debug("Logout failed: %s", err)
