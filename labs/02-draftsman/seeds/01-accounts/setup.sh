#!/bin/bash
set -euo pipefail

addgroup telemetry
adduser -D -s /bin/bash -G telemetry svc_telemetry
echo "svc_telemetry:TelemetrySvc_2026!" | chpasswd
