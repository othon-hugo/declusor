#!/bin/bash
set -euo pipefail

# [VECTOR 1] Overly permissive sudoers rules (GTFOBins)
chmod 440 /etc/sudoers.d/player

# [VECTOR 2] SUID bit on /bin/cat
chmod 4755 /bin/cat

# [VECTOR 3] World-writable root cron script
chmod 777 /opt/backup.sh
chmod 600 /etc/crontabs/root

# [VECTOR 4] World-writable /etc/passwd
chmod 666 /etc/passwd

# [EXTRA] World-readable CIFS mount credentials
chmod 644 /etc/cifs-credentials
