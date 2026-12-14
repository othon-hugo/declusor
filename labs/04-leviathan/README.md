# Lab 04: Leviathan (Difficulty: Expert)

**Leviathan** simulates a hardened production edge gateway running in a hybrid Kubernetes/WireGuard network topology with `--privileged` container flags enabled.

## Services & Architecture

- **OpenSSH Server**: Port `2204`
- **Privileged Container Runtime**: `--privileged` with full capabilities (`CAP_SYS_ADMIN`)
- **Simulated Mesh & Orchestration Mounts**: Kubernetes ServiceAccounts, WireGuard/IPsec configs, and process core dumps.

## Accessing Host Services

Use `host.containers.internal` rather than `localhost` to reach a service on the
host. See the [shared host-access instructions](../README.md#accessing-services-on-the-host).

## Artifacts & Attack Vectors

1. **Orchestration Secrets (`seeds/02-orchestration`)**:
   - Kubernetes ServiceAccount mount (`/var/run/secrets/kubernetes.io/serviceaccount/{namespace,token,ca.crt}`).
   - Edge agent config (`/etc/kubernetes/edge-agent.env`) and runtime secrets (`/run/secrets/vault_unseal_key`, `/run/secrets/etcd_client.key`).
2. **Network & Mesh Configs (`seeds/03-network`)**:
   - WireGuard private key and topology (`/etc/wireguard/wg0.conf`) and IPsec pre-shared key (`/etc/ipsec.secrets`).
3. **Forensic & Capability Vectors (`seeds/04-forensics`, `seeds/05-capabilities`)**:
   - **Core Dump Analysis**: `/var/crash/edge-auth.core` (referenced by `/var/log/edge-auth/crash-report.txt`) contains in-memory plaintext strings, including container root authentication tokens.
   - **File Capabilities**: `/usr/bin/tar` has `cap_dac_read_search+ep` assigned (logged in `/var/log/edge-auth/backup-audit.log`), allowing arbitrary file reading (`/root/.ssh/id_rsa`).
4. **Host Breakout Vector**:
   - Once container root is achieved, competitors identify `CAP_SYS_ADMIN` and exploit `cgroups` (`release_agent`) or direct host device mounting to escape the container and compromise the underlying Linux host.

## Takeaways

- Avoid running workloads in `--privileged` mode or granting unnecessary Linux capabilities (`CAP_SYS_ADMIN`, `CAP_DAC_READ_SEARCH`).
- Disable core dumps in production environments (`ulimit -c 0` or systemd-coredump restrictions) to prevent memory harvesting attacks. Implement runtime detection tools like Falco to catch `release_agent` modifications instantly.
