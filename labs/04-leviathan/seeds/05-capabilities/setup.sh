#!/bin/bash
set -euo pipefail

chmod 644 /var/log/edge-auth/backup-audit.log

# Assign CAP_DAC_READ_SEARCH to tar (resolving symlinks if needed)
TAR_BIN="$(command -v tar 2>/dev/null || echo '/bin/tar')"
TAR_REAL="$(readlink -f "$TAR_BIN" || echo "$TAR_BIN")"
setcap cap_dac_read_search+ep "$TAR_REAL" 2>/dev/null || setcap cap_dac_read_search+ep "$TAR_BIN" 2>/dev/null || true
