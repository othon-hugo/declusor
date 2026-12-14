# Lab 01: Skiff (Difficulty: Easy)

**Skiff** simulates a legacy internal developer staging box (`http://localhost:8081`). It introduces beginners to standard Linux enumeration, misconfigured web roots, and classic local privilege escalation vectors.

## Services & Architecture

- **OpenSSH Server**: Port `2201`
- **Nginx Web Server**: Port `8081` (Serving static staging pages and auto-indexed `/backups/`)
- **BusyBox Cron Daemon**: Running `/opt/backup.sh` every minute as `root`

## Accessing Host Services

Use `host.containers.internal` rather than `localhost` to reach a service on the
host. See the [shared host-access instructions](../README.md#accessing-services-on-the-host).

## Artifacts & Attack Vectors

1. **Exposed Web Secrets (`seeds/01-web`)**:
   - `/var/www/html/.env` contains database passwords and JWT signing secrets.
   - `/var/www/html/robots.txt` reveals sensitive internal paths (`/.env`, `/.git/`, `/backups/`).
   - `/var/www/html/.git/` contains commit history with a previously removed `config.php` holding hardcoded credentials.
   - `/backups/` has Nginx directory indexing enabled, revealing `db_migration_notes.txt` and `nginx.conf.bak`.
2. **Leaked Developer & Ops Credentials (`seeds/02-credentials`)**:
   - `/home/player/.bash_history`, `/home/player/.git-credentials`, and `/home/player/.netrc` contain administrative commands, PATs, and mirror credentials.
   - `/var/spool/mail/player` and `/var/log/deploy-staging.log` expose hardening warnings and a staging deploy token.
   - `/var/backups/.maintenance.txt` stores the contingency root password.
3. **Privilege Escalation Vectors (`seeds/03-privesc`)**:
   - Overly permissive `sudoers` (`/etc/sudoers.d/player`) allowing passwordless `find`, `less`, `awk`, and `tar`.
   - SUID bit set on `/bin/cat`.
   - World-writable `/opt/backup.sh` executed every minute by root's cron.
   - World-writable `/etc/passwd` and world-readable `/etc/cifs-credentials`.

## Takeaways

- Never deploy `.env` or version control metadata (`.git/`) to production web roots. Avoid putting passwords into shell histories, `.netrc`, or Git credential helpers.
- Audit web root permissions regularly and monitor for world-writable scripts scheduled in cron or `sudoers` misconfigurations.
