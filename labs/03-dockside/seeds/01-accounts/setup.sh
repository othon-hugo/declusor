#!/bin/bash
set -euo pipefail

chmod 644 /etc/ssh/sshd_config.d/20-dockside.conf

# Create 'devops' user (holds docker socket privileges at runtime)
adduser -D -s /bin/bash devops
echo "devops:DevOps_Master_2026!" | chpasswd

# Generate SSH keypair for 'devops' so player can pivot via SSH key found in tfstate
mkdir -p /home/devops/.ssh
ssh-keygen -t ed25519 -f /home/devops/.ssh/id_ed25519 -N "" -C "devops@dockside.declusor.local"
cp /home/devops/.ssh/id_ed25519.pub /home/devops/.ssh/authorized_keys
chown -R devops:devops /home/devops/.ssh
chmod 700 /home/devops/.ssh
chmod 600 /home/devops/.ssh/authorized_keys /home/devops/.ssh/id_ed25519
