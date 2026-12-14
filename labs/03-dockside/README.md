# Lab 03: Dockside (Difficulty: Hard)

**Dockside** simulates a shared CI/CD build runner and Infrastructure-as-Code (IaC) management workspace. It bridges developer secret management failures with container orchestration attacks.

## Services & Architecture

- **OpenSSH Server**: Port `2203`
- **Mounted Host Docker Socket**: `/var/run/docker.sock`

## Accessing Host Services

Use `host.containers.internal` rather than `localhost` to reach a service on the
host. See the [shared host-access instructions](../README.md#accessing-services-on-the-host).

## Artifacts & Attack Vectors

1. **IaC State & Config Leaks (`seeds/02-iac`)**:
   - `/opt/infra/terraform.tfstate.backup` stores unencrypted resource attributes, including the raw Ed25519 private SSH key for `devops` and RDS credentials.
   - `/opt/infra/terraform.tfvars`, `/opt/infra/ansible/inventory.ini`, `/opt/infra/ansible/.vault_pass`, and `/opt/infra/ansible/group_vars/all.yml` expose staging secrets and inventory metadata.
2. **CI/CD Runner Artifacts (`seeds/03-cicd`)**:
   - `/etc/gitlab-runner/config.toml` and `/opt/infra/.gitlab-ci.yml` expose runner registration tokens and Docker socket volume mounts.
   - `/var/log/gitlab-runner/build-4821.log` leaks a temporary CI job token and points to local Terraform state backups.
3. **Cloud & Package Registry Credentials (`seeds/04-cloud`)**:
   - Inside `/home/devops`: `~/.aws/{credentials,config}`, `~/.docker/config.json`, `~/.npmrc`, `~/.pypirc`, and `~/.kube/config`.
4. **Container Escape Vector**:
   - The `player` account pivots to `devops` using the harvested private key.
   - The `devops` user belongs to the Docker socket group, allowing container breakout via sibling container spawning (`docker run -v /:/host ...`).

## Takeaways

- Never store unencrypted state files (`terraform.tfstate`) locally on build agents; always use remote encrypted backends (e.g., Terraform Cloud, S3 with KMS).
- Mounting `/var/run/docker.sock` into CI containers grants full host root access. Use rootless container builders (like Kaniko or Podman) to eliminate Docker daemon exposure.
