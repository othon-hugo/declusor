#!/bin/bash
set -euo pipefail

chmod 644 \
    /etc/gitlab-runner/config.toml \
    /opt/infra/.gitlab-ci.yml \
    /var/log/gitlab-runner/build-4821.log
