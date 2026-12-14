#!/bin/bash
set -euo pipefail

# Restrict SUID healthcheck binary to root:telemetry (chmod 4750)
chown root:telemetry /usr/local/bin/healthcheck
chmod 4750 /usr/local/bin/healthcheck

chmod 644 /var/log/telemetry/healthcheck.log
