# Declusor Labs — Enterprise Security & Breakout Labs

Welcome to **Declusor Labs**, a semi-realistic, multi-tiered security training platform designed for **Red Teamers, Blue Teamers, Software Developers, DevOps Engineers, SREs, and CTF players**.

Instead of abstract puzzles, these four progressive Alpine-based labs simulate a fictional shipping logistics organization. Each environment combines misconfigured services, exposed developer artifacts, vulnerable code patterns, and infrastructure integration flaws.

## Challenge Matrix

| Directory       | Lab Name      | Difficulty | SSH Port | Web/API Port | Primary Focus & Attack Vector                                             | Target Flag & Scope            |
| :-------------- | :------------ | :--------: | :------: | :----------: | :------------------------------------------------------------------------ | :----------------------------- |
| `01-skiff/`     | **Skiff**     |  **Easy**  |  `2201`  |    `8081`    | Web hygiene, exposed `.env`/`.git`, SUID, Sudo, Writable Cron             | `/root/flag.txt` _(Container)_ |
| `02-draftsman/` | **Draftsman** | **Medium** |  `2202`  |    `8082`    | Runtime `/proc` leaks, Redis/SQLite dumps, SUID PATH hijacking            | `/root/flag.txt` _(Container)_ |
| `03-dockside/`  | **Dockside**  |  **Hard**  |  `2203`  |    _N/A_     | IaC state leakage (`terraform.tfstate`), CI/CD secrets, `docker.sock`     | Host `/root/flag.txt` _(Host)_ |
| `04-leviathan/` | **Leviathan** | **Expert** |  `2204`  |    _N/A_     | Linux capabilities (`cap_dac_read_search`), core dumps, Privileged Escape | Host `/root/flag.txt` _(Host)_ |

## Global Credentials

| Parameter         | Value       |
| :---------------- | :---------- |
| **Username**      | `player`    |
| **Password**      | `declusor`  |
| **Default Shell** | `/bin/bash` |
| **Target Host**   | `127.0.0.1` |

> [!WARNING]
> **Security Note**: Direct SSH root login is strictly disabled (`PermitRootLogin no`). Competitors must authenticate as the low-privileged `player` account and leverage local enumeration to escalate.

## Quick Start & Management

The repository is fully managed via a modular `Makefile` at the root:

```bash
# Build all 4 challenge container images
make labs-build

# Start all containers in the background
make labs-run

# Check container status and mapped ports
make labs-status

# Connect directly to a specific lab (e.g., Skiff)
make ssh-01

# Stop and clean up all resources
make labs-clean
```

Podman is the default container engine. To use Docker instead, set `CONTAINER_ENGINE=docker`, for example: `make CONTAINER_ENGINE=docker labs-run`.

## Accessing Services on the Host

Declusor's listener runs on the host and prints a launcher containing its configured address. Bind Declusor to all host interfaces (or to the address used by the container's host gateway), for example:

```bash
declusor 0.0.0.0 4444
```

Before running Declusor's printed launcher inside a lab container, replace its host address with `host.containers.internal`, keeping the port and rest of the command unchanged. For example, change `0.0.0.0:4444` in the output to `host.containers.internal:4444`. The address `0.0.0.0` is for binding the listener and should not be used as the client's destination.

> [!IMPORTANT]
> Do not use `localhost` in the launcher; inside the container it refers to the container itself. A listener bound only to `127.0.0.1` cannot be reached through the host gateway. The host firewall must also allow connections to the listener port.
