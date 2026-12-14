#!/bin/bash
set -euo pipefail

mkdir -p /var/lib/draftsman
sqlite3 /var/lib/draftsman/vessels.db < "${SEED_DIR}/data/vessels.sql"
chmod 644 /var/lib/draftsman/vessels.db

chmod 600 /usr/local/share/draftsman/redis.seed
chmod 644 /etc/draftsman/telemetry.conf

chown svc_telemetry:telemetry \
    /home/svc_telemetry/.pgpass \
    /home/svc_telemetry/.my.cnf \
    /home/svc_telemetry/.rediscli_history
chmod 600 \
    /home/svc_telemetry/.pgpass \
    /home/svc_telemetry/.my.cnf \
    /home/svc_telemetry/.rediscli_history
