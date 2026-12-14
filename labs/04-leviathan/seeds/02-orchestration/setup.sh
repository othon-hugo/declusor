#!/bin/bash
set -euo pipefail

K8S_DIR="/var/run/secrets/kubernetes.io/serviceaccount"
chmod 644 "$K8S_DIR/namespace" "$K8S_DIR/token" "$K8S_DIR/ca.crt"
chmod 640 /run/secrets/vault_unseal_key /run/secrets/etcd_client.key
chmod 644 /etc/kubernetes/edge-agent.env
