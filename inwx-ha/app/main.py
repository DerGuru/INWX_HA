"""Entry point: periodically syncs the connection's public IPv4/IPv6 to INWX A/AAAA records."""
from __future__ import annotations

import logging
import signal
import sys
import time
from pathlib import Path

from . import ipv4, ipv6
from .config import Config
from .inwx_ddns import InwxError, InwxSession

_RECORD_TYPE = {"ipv6": "AAAA", "ipv4": "A"}

_LOG_LEVELS = {
    "trace": logging.DEBUG, "debug": logging.DEBUG, "info": logging.INFO,
    "notice": logging.INFO, "warning": logging.WARNING, "error": logging.ERROR,
    "fatal": logging.CRITICAL,
}

log = logging.getLogger("inwx-ddns")

_stop = False


def _handle_signal(signum, _frame):
    global _stop
    _stop = True
    log.info("Signal %s received, shutting down ...", signum)


def _read_state(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def _write_state(path: Path, value: str) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(value, encoding="utf-8")
    except OSError as err:
        log.warning("Could not write state file (%s): %s", path, err)


def _clear_state(cfg: Config) -> None:
    for family in ("ipv6", "ipv4"):
        try:
            cfg.state_path(family).unlink()
        except OSError:
            pass


def _detect_address(cfg: Config, family: str):
    if family == "ipv6":
        return ipv6.detect(
            interface=cfg.interface,
            exclude_temporary=cfg.exclude_temporary,
            address_filter=cfg.address_filter,
            external_url=cfg.ipv6_external_url,
        )
    return ipv4.detect(external_url=cfg.ipv4_external_url)


def _pending_updates(cfg: Config) -> tuple[list[tuple[str, str, Path]], bool]:
    """Detect the current addresses and return those that differ from the cached state."""
    pending: list[tuple[str, str, Path]] = []
    ok = True
    for family in ("ipv6", "ipv4"):
        enabled = cfg.enable_ipv6 if family == "ipv6" else cfg.enable_ipv4
        if not enabled:
            continue
        record_type = _RECORD_TYPE[family]
        address = _detect_address(cfg, family)
        if not address:
            log.warning("No %s address determined - skipping %s.",
                        family.upper(), record_type)
            ok = False
            continue
        state_path = cfg.state_path(family)
        if address == _read_state(state_path):
            log.debug("%s unchanged (%s) - no API call.", record_type, address)
            continue
        pending.append((record_type, address, state_path))
    return pending, ok


def run_once(cfg: Config) -> bool:
    pending, ok = _pending_updates(cfg)
    if not pending:
        return ok

    # One login for all records of this run (A and AAAA share the session).
    try:
        with InwxSession(username=cfg.username, password=cfg.password,
                         shared_secret=cfg.shared_secret, use_ote=cfg.use_ote) as session:
            for record_type, address, state_path in pending:
                log.info("Syncing %s %s -> %s ...", record_type, cfg.fqdn, address)
                try:
                    result = session.sync_record(
                        record_type=record_type,
                        domain=cfg.domain,
                        name=cfg.fqdn,
                        content=address,
                        ttl=cfg.ttl,
                        create_if_missing=cfg.create_if_missing,
                    )
                except InwxError as err:
                    log.error("%s", err)
                    ok = False
                    continue
                log.info("%s %s: %s (%s).", record_type, cfg.fqdn, result, address)
                _write_state(state_path, address)
    except InwxError as err:
        log.error("%s", err)
        return False
    except Exception:  # noqa: BLE001 - loop should continue on network/API errors
        log.exception("Unexpected error during INWX update")
        return False
    return ok


def main() -> int:
    cfg = Config.load()
    logging.basicConfig(
        level=_LOG_LEVELS.get(cfg.log_level, logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        stream=sys.stdout,
    )
    errors = cfg.validate()
    if errors:
        for e in errors:
            log.error("Configuration error: %s", e)
        return 2

    signal.signal(signal.SIGTERM, _handle_signal)
    signal.signal(signal.SIGINT, _handle_signal)

    families = ", ".join(f for f, on in (("IPv6", cfg.enable_ipv6), ("IPv4", cfg.enable_ipv4)) if on)
    log.info("INWX DDNS started. Record=%s Families=[%s] Interval=%ss OTE=%s",
             cfg.fqdn, families, cfg.interval, cfg.use_ote)

    # Drop cached addresses on start, so a (re)start always re-syncs and picks up
    # config changes (e.g. a new record name) even when the IP itself is unchanged.
    _clear_state(cfg)

    if cfg.interval <= 0:
        return 0 if run_once(cfg) else 1

    while not _stop:
        run_once(cfg)
        for _ in range(cfg.interval):
            if _stop:
                break
            time.sleep(1)
    log.info("Stopped.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
