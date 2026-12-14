#!/bin/bash
set -euo pipefail

# Root has a distinct password discoverable via /var/backups/.maintenance.txt
echo "root:SkiffRootPass2026!" | chpasswd

chown player:player /home/player/.bash_history /home/player/.git-credentials /home/player/.netrc
chmod 600 /home/player/.bash_history /home/player/.git-credentials /home/player/.netrc

chmod 644 /var/backups/.maintenance.txt /var/log/deploy-staging.log

chown player:mail /var/spool/mail/player
chmod 660 /var/spool/mail/player
