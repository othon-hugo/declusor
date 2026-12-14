# Lab 02: Draftsman (Difficulty: Medium)

**Draftsman** simulates an internal vessel telemetry processing node. It introduces intermediate concepts: runtime environment leaks via `/proc`, database credential harvesting, and C binary SUID exploitation through `PATH` variable manipulation.

## Services & Architecture

- **OpenSSH Server**: Port `2202`
- **Python Telemetry API**: Port `8082` (`/`, `/health`, `/metrics`)
- **Local Redis Instance**: Port `6379` (Unauthenticated local cache)
- **SQLite Database**: `/var/lib/draftsman/vessels.db`

## Accessing Host Services

Use `host.containers.internal` rather than `localhost` to reach a service on the
host. See the [shared host-access instructions](../README.md#accessing-services-on-the-host).

## Artifacts & Attack Vectors

1. **Runtime Leaks (`seeds/03-service`)**:
   - The Python background daemon (`/opt/telemetry/telemetry_daemon.py`) runs as user `svc_telemetry`, passing sensitive API keys and environment variables inspectable via `/proc/<PID>/environ` and `/proc/<PID>/cmdline`.
   - `/health` and `/metrics` expose process metadata and configuration paths.
2. **Caching & Database Artifacts (`seeds/02-databases`)**:
   - Unauthenticated local Redis server containing session tokens, database DSNs, and service credentials.
   - SQLite database (`/var/lib/draftsman/vessels.db`) storing vessel telemetry, service account hints, and maintenance logs.
   - World-readable service configuration (`/etc/draftsman/telemetry.conf`) and client helper files (`~/.pgpass`, `~/.my.cnf`, `~/.rediscli_history`) storing plaintext credentials.
3. **Privilege Escalation Vector (`seeds/04-privesc`)**:
   - Custom compiled C binary (`/usr/local/bin/healthcheck`) owned by `root:telemetry` with the SUID bit set (`4750`). It invokes `system("uptime")` without an absolute path.
   - `/var/log/telemetry/healthcheck.log` records periodic executions and hints at the relative binary invocation.
   - Competitors pivot to `svc_telemetry` (using harvested credentials), leverage `telemetry` group membership, and execute `PATH` hijacking to escalate to `root`.

## Takeaways

- Understand that environment variables are easily read by anyone on the same system unless `/proc` is mounted with `hidepid=2`. Always use absolute executable paths inside system calls (`/usr/bin/uptime` instead of `uptime`).
- Restrict access to local caching engines (Redis) with proper authentication and avoid storing plaintext credentials in client history or dotfiles.
