#!/bin/bash
set -euo pipefail

chmod 644 /etc/ssh/sshd_config.d/20-leviathan.conf

# Complex container root password (discoverable via core dump)
echo "root:Leviathan_Edge_Root_2026!" | chpasswd

# Configure container root SSH key for local root pivot (readable via cap_dac_read_search)
mkdir -p /root/.ssh
ssh-keygen -t rsa -b 2048 -f /root/.ssh/id_rsa -N "" -C "root@leviathan.declusor.local"
cp /root/.ssh/id_rsa.pub /root/.ssh/authorized_keys
chmod 700 /root/.ssh
chmod 600 /root/.ssh/id_rsa /root/.ssh/authorized_keys
