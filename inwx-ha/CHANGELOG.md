# Changelog

## 1.1.2
- Record TTL is minimum 300 seconds (5 minutes) now, as INWX does not allow lower values. The add-on will refuse to start with a lower value.

## 1.1.1
- Reconcile on every (re)start: cached addresses are cleared at startup, so a changed
  `record`/`domain` takes effect even when the IP itself is unchanged.

## 1.1.0
- IPv4 support (A record) in addition to IPv6 (AAAA); selectable via `enable_ipv4`/`enable_ipv6`.
- IPv4 is determined via an external echo service (`ipv4_external_url`, default api.ipify.org)
  as the public WAN address; IPv6 is still determined locally first.
- Separate state files per protocol family (`last_ipv4.txt`, `last_ipv6.txt`).

## 1.0.0
- Initial version: detects the host's stable global IPv6 and maintains an AAAA record
  at INWX. Runs as a Home Assistant add-on and as a standalone container
  (docker-compose) or cron job.
