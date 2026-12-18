"""Configuration for the INWX DDNS app.

Reads Home Assistant add-on options from /data/options.json (if present) and lets
every value be overridden via an environment variable. This way the same code runs
unchanged as an HA add-on and as a standalone container/cron job.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path

OPTIONS_PATH = Path("/data/options.json")

# INWX does not accept record TTLs below 300 s; matches the add-on schema int(300,86400).
MIN_TTL = 300
MAX_TTL = 86400


def _load_options_file() -> dict:
    if OPTIONS_PATH.is_file():
        try:
            return json.loads(OPTIONS_PATH.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {}
    return {}


def _get(options: dict, key: str, env: str, default):
    """Environment variable takes precedence, then add-on option, then default."""
    value = os.environ.get(env)
    if value is not None and value != "":
        return value
    if key in options and options[key] not in (None, ""):
        return options[key]
    return default


def _as_bool(value) -> bool:
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in ("1", "true", "yes", "on")


def _as_int(value, default: int) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


@dataclass
class Config:
    username: str
    password: str
    shared_secret: str
    domain: str
    record: str
    ttl: int
    interval: int
    enable_ipv6: bool
    enable_ipv4: bool
    interface: str
    exclude_temporary: bool
    create_if_missing: bool
    use_ote: bool
    address_filter: str
    ipv6_external_url: str
    ipv4_external_url: str
    state_dir: str
    log_level: str

    @classmethod
    def load(cls) -> "Config":
        o = _load_options_file()
        return cls(
            username=str(_get(o, "inwx_username", "INWX_USERNAME", "")).strip(),
            password=str(_get(o, "inwx_password", "INWX_PASSWORD", "")),
            shared_secret=str(_get(o, "inwx_shared_secret", "INWX_SHARED_SECRET", "")).strip(),
            domain=str(_get(o, "domain", "INWX_DOMAIN", "")).strip().rstrip(".").lower(),
            record=str(_get(o, "record", "INWX_RECORD", "")).strip().rstrip(".").lower(),
            ttl=_as_int(_get(o, "record_ttl", "INWX_RECORD_TTL", 300), 300),
            interval=_as_int(_get(o, "interval_seconds", "INWX_INTERVAL", 300), 300),
            enable_ipv6=_as_bool(_get(o, "enable_ipv6", "INWX_ENABLE_IPV6", True)),
            enable_ipv4=_as_bool(_get(o, "enable_ipv4", "INWX_ENABLE_IPV4", False)),
            interface=str(_get(o, "interface", "INWX_INTERFACE", "")).strip(),
            exclude_temporary=_as_bool(_get(o, "exclude_temporary", "INWX_EXCLUDE_TEMPORARY", True)),
            create_if_missing=_as_bool(_get(o, "create_if_missing", "INWX_CREATE_IF_MISSING", True)),
            use_ote=_as_bool(_get(o, "use_ote", "INWX_USE_OTE", False)),
            address_filter=str(_get(o, "address_filter", "INWX_ADDRESS_FILTER", "")).strip(),
            ipv6_external_url=str(_get(o, "ipv6_external_url", "INWX_IPV6_EXTERNAL_URL", "")).strip(),
            ipv4_external_url=str(_get(o, "ipv4_external_url", "INWX_IPV4_EXTERNAL_URL",
                                        "https://api.ipify.org")).strip(),
            state_dir=str(_get(o, "state_dir", "INWX_STATE_DIR", "")).strip(),
            log_level=str(_get(o, "log_level", "INWX_LOG_LEVEL", "info")).strip().lower(),
        )

    def validate(self) -> list[str]:
        errors = []
        if not self.username:
            errors.append("inwx_username is missing")
        if not self.password:
            errors.append("inwx_password is missing")
        if not self.domain:
            errors.append("domain is missing")
        if not self.record:
            errors.append("record is missing")
        if not MIN_TTL <= self.ttl <= MAX_TTL:
            errors.append(f"record_ttl must be between {MIN_TTL} and {MAX_TTL} seconds "
                          f"(INWX minimum is {MIN_TTL}), got {self.ttl}")
        if not self.enable_ipv4 and not self.enable_ipv6:
            errors.append("enable at least one protocol family (enable_ipv4/enable_ipv6)")
        return errors

    @property
    def fqdn(self) -> str:
        """Full hostname of the record (INWX expects the FQDN in 'name')."""
        if not self.record:
            return ""
        if self.record in ("@", self.domain):
            return self.domain
        if self.record.endswith("." + self.domain):
            return self.record
        return f"{self.record}.{self.domain}"

    def state_path(self, family: str) -> Path:
        if self.state_dir:
            base = Path(self.state_dir)
        elif Path("/data").is_dir():
            base = Path("/data")
        else:
            base = Path("state")
        return base / f"last_{family}.txt"
