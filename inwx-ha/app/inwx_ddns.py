"""Thin wrapper around the INWX DomRobot client to maintain A/AAAA records."""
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


def _as_int(value) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


class InwxSession:
    """One logged-in DomRobot session, used as a context manager.

    A single login per sync run keeps the API traffic low and avoids logging in
    twice in a row with the same 2FA/TOTP code when both A and AAAA are synced.
    """

    def __init__(self, *, username: str, password: str, shared_secret: str = "",
                 use_ote: bool = False) -> None:
        api_url = ApiClient.API_OTE_URL if use_ote else ApiClient.API_LIVE_URL
        self._api = ApiClient(api_url=api_url, api_type=ApiType.JSON_RPC, debug_mode=False)
        self._username = username
        self._password = password
        self._shared_secret = shared_secret

    def __enter__(self) -> "InwxSession":
        _check(self._api.login(self._username, self._password, self._shared_secret or None),
               "Login")
        return self

    def __exit__(self, *_exc) -> None:
        try:
            self._api.logout()
        except Exception as err:  # noqa: BLE001 - a logout failure must not break the flow
            log.debug("Logout failed: %s", err)

    def sync_record(self, *, record_type: str, domain: str, name: str, content: str,
                    ttl: int, create_if_missing: bool = True) -> str:
        """Ensure the <record_type> record <name> in <domain> points to <content> with <ttl>.

        record_type is "A" (IPv4) or "AAAA" (IPv6).
        Returns: "unchanged", "updated" or "created".
        """
        info = _check(
            self._api.call_api("nameserver.info", {"domain": domain, "type": record_type}),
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
            same_content = str(match.get("content", "")).strip().lower() == content.lower()
            same_ttl = _as_int(match.get("ttl")) == ttl
            if same_content and same_ttl:
                return "unchanged"
            _check(
                self._api.call_api("nameserver.updateRecord",
                                   {"id": match["id"], "content": content, "ttl": ttl}),
                "nameserver.updateRecord",
            )
            return "updated"

        if not create_if_missing:
            raise InwxError(
                f"{record_type} record {name} does not exist and create_if_missing is disabled"
            )

        _check(
            self._api.call_api("nameserver.createRecord",
                               {"domain": domain, "type": record_type,
                                "name": name, "content": content, "ttl": ttl}),
            "nameserver.createRecord",
        )
        return "created"
