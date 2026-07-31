# INWX DDNS (IPv4/IPv6)

Automatically keeps **A and/or AAAA records at INWX** pointed at your connection's current
public IPv4 / global IPv6 address. Intended for connections with a **dynamic prefix /
dynamic IPv4** (e.g. Telekom/Congstar dual-stack): when the delegated IPv6 prefix or the WAN
IPv4 changes, the respective record is updated so Home Assistant stays reachable via DNS.
IPv4 and IPv6 can be enabled individually via checkbox (`enable_ipv4` / `enable_ipv6`).

Matches the scenario from `../TargetUnifi.md`: *"HA directly via IPv6 would need its own
DDNS on HA (AAAA of the HA global IPv6; suffix stable, privacy extensions off)."*

## Architecture & design decisions

- **Add-on _and_ standalone in one.** The core is a plain Python program (`app/`) that runs
  both as an HA add-on (configuration via the add-on UI) and as a standalone
  `docker-compose` container or cron job. So you are **not** tied to HA OS / Supervised -
  but an add-on does require them.
- **IPv6 local, IPv4 external - deliberately different.** The **IPv6** is read directly on
  the host via `ip -6 addr` (an external echo service would return the *temporary* instead of
  the *stable* address when privacy extensions are enabled; temporary/deprecated are filtered
  out). The **IPv4**, by contrast, is the public **WAN address** - behind NAT the host only
  knows its private IPv4, so IPv4 is necessarily determined via an external service
  (`ipv4_external_url`, default `api.ipify.org`).
- **Minimal API traffic.** The last written address is remembered per protocol in
  `/data/last_ipv6.txt` and `/data/last_ipv4.txt`; INWX is contacted only on a **change**.
- **No custom integration.** An HA integration is only worthwhile if you need the IP as a
  sensor/trigger in HA - for a pure background sync that is overkill.

## Prerequisites

1. **INWX account** with the domain whose A/AAAA record should be maintained.
2. **API access**: INWX uses the same credentials as the web interface. Recommendation:
   create a **separate user/sub-account** with nameserver permissions only.
3. **2FA (optional):** If enabled for the account, the **Base32 shared secret**
   (the string behind the QR code) is required (`inwx_shared_secret`).
4. **Global IPv6 on the HA host:** The host must obtain a global IPv6 via SLAAC, with
   **privacy extensions off** (stable interface identifier). In the UniFi target
   architecture HA sits in the IoT VLAN with its own /64 from the delegated prefix.

> **Reachability != DNS.** This service only writes the DNS record. For HA to be reachable
> from outside via IPv6 you additionally need - as described in `../TargetUnifi.md` - to open
> the **firewall on the FRITZ!Box _and_ the UCG** for the HA host and to expose HA only via
> **HTTPS + 2FA** (an open port 8123 gets scanned by bots). Alternatively, do not expose HA
> at all and use WireGuard for access.

## Install as a Home Assistant add-on (HA OS / Supervised)

1. Copy the `inwx-ipv6-ddns/` folder into the **`/addons/`** directory of your HA
   installation (via the Samba/SSH add-on or file access).
2. In HA: **Settings → Add-ons → Add-on Store → ⋮ → Check for updates** (reload).
   The local add-on **"INWX DDNS (IPv4/IPv6)"** appears under *Local add-ons*.
3. Open the add-on → **Install**.
4. Fill in the **Configuration** tab (see table) and save.
5. **Start**. Check the logs on the **Log** tab.

The add-on runs with `host_network` so it can see the host's global IPv6 addresses.

## Install as a standalone container (HA Container/Core or any Docker host, Linux)

```bash
cd inwx-ipv6-ddns
cp .env.example .env
# fill in .env with credentials, domain and record
docker compose up -d --build
docker compose logs -f
```

`network_mode: host` is required so the container can see the host IPv6.

**Once / cron:** set `INWX_INTERVAL=0` and start the container via cron
(`docker compose run --rm inwx-ipv6-ddns`).

## Configuration

| Add-on option / ENV | Description | Default |
| --- | --- | --- |
| `inwx_username` / `INWX_USERNAME` | INWX username | - (required) |
| `inwx_password` / `INWX_PASSWORD` | INWX password | - (required) |
| `inwx_shared_secret` / `INWX_SHARED_SECRET` | Base32 secret for 2FA | empty |
| `domain` / `INWX_DOMAIN` | Zone at INWX, e.g. `example.com` | - (required) |
| `record` / `INWX_RECORD` | Hostname for A/AAAA (FQDN or subdomain), e.g. `ha.example.com` | - (required) |
| `enable_ipv6` / `INWX_ENABLE_IPV6` | Maintain AAAA record (IPv6) | `true` |
| `enable_ipv4` / `INWX_ENABLE_IPV4` | Maintain A record (IPv4) | `false` |
| `record_ttl` / `INWX_RECORD_TTL` | TTL in seconds | `300` |
| `interval_seconds` / `INWX_INTERVAL` | Check interval in seconds (`0` = once, standalone only) | `300` |
| `interface` / `INWX_INTERFACE` | Network interface for IPv6; empty = auto | empty |
| `exclude_temporary` / `INWX_EXCLUDE_TEMPORARY` | Ignore temporary IPv6 privacy addresses | `true` |
| `create_if_missing` / `INWX_CREATE_IF_MISSING` | Create A/AAAA if it does not exist | `true` |
| `use_ote` / `INWX_USE_OTE` | INWX test system (OTE) instead of live | `false` |
| `address_filter` / `INWX_ADDRESS_FILTER` | Regex to choose among multiple global IPv6 addresses | empty |
| `ipv6_external_url` / `INWX_IPV6_EXTERNAL_URL` | Optional external IPv6 fallback (IPv6-only domain) | empty |
| `ipv4_external_url` / `INWX_IPV4_EXTERNAL_URL` | Service to determine the public IPv4 (IPv4-only domain) | `https://api.ipify.org` |
| `log_level` / `INWX_LOG_LEVEL` | `trace`…`fatal` | `info` |

### Tips

- **Test first:** `use_ote: true` writes against the INWX test system (ote.inwx.com)
  without touching the live zone.
- **Multiple global IPv6:** If the host has several global addresses, use `address_filter`
  (regex, e.g. on the known stable suffix) to pick the right one.

## 2FA & shared secret

INWX uses a **TOTP scheme** for 2FA (like Google Authenticator). When you enable it, INWX
shows a QR code; the **Base32 string behind it is the "shared secret"**. Since an automated
service cannot type a 6-digit code, the DomRobot client computes the code from this secret
itself.

- **Where to get it:** When setting up 2FA in the INWX web interface, click *"Can't scan /
  show code manually"* - the displayed Base32 text is the secret. Afterwards it is only
  visible again by **disabling and re-enabling** 2FA.
- **Recommendation:** Putting the password **and** the shared secret together in the config
  effectively cancels the second factor. It is cleaner to use a **dedicated sub-account with
  nameserver permissions only and without 2FA** - then `inwx_shared_secret` stays empty. Only
  use the secret if 2FA is mandatory for the account.

## Security

- Credentials live in the add-on options (Supervisor) or in `.env` - `.env` is excluded via
  `.gitignore` and should not be shared.
- The DomRobot debug mode is deliberately **off** (it would log the password/2FA token).
- Prefer a **restricted sub-account** with nameserver permissions only.

## Project structure

```
inwx-ipv6-ddns/
├── app/
│   ├── config.py       # configuration (options.json + ENV)
│   ├── ipv6.py         # determine the host's global IPv6 (local)
│   ├── ipv4.py         # determine the public IPv4 (external service)
│   ├── inwx_ddns.py    # INWX DomRobot wrapper (create/update A/AAAA)
│   └── main.py         # loop / single run
├── config.yaml         # HA add-on manifest
├── Dockerfile
├── docker-compose.yaml # standalone
├── .env.example
├── requirements.txt
├── CHANGELOG.md
└── README.md
```

Based on the official [INWX DomRobot Python client](https://github.com/inwx/python-client)
(`pip install inwx-domrobot`).
