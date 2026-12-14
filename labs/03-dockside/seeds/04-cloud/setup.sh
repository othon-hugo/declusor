#!/bin/bash
set -euo pipefail

chown -R devops:devops \
    /home/devops/.aws \
    /home/devops/.docker \
    /home/devops/.kube \
    /home/devops/.npmrc \
    /home/devops/.pypirc

chmod 600 \
    /home/devops/.aws/credentials \
    /home/devops/.aws/config \
    /home/devops/.docker/config.json \
    /home/devops/.kube/config \
    /home/devops/.npmrc \
    /home/devops/.pypirc
