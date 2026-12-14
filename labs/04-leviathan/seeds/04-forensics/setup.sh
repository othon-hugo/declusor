#!/bin/bash
set -euo pipefail

python3 "${SEED_DIR}/scripts/generate_coredump.py"
chmod 644 /var/crash/edge-auth.core /var/log/edge-auth/crash-report.txt
