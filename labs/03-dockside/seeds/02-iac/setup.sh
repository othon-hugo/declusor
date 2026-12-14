#!/bin/bash
set -euo pipefail

# Render Terraform state backup injecting the generated Ed25519 private key
python3 -c '
import json, pathlib, sys
tpl = pathlib.Path(sys.argv[1]).read_text()
key = pathlib.Path(sys.argv[2]).read_text()
pathlib.Path(sys.argv[3]).write_text(tpl.replace("\"__PRIV_KEY_ESCAPED__\"", json.dumps(key)))
' "${SEED_DIR}/templates/terraform.tfstate.backup.tpl" \
  /home/devops/.ssh/id_ed25519 \
  /opt/infra/terraform.tfstate.backup

chmod 644 \
    /opt/infra/terraform.tfstate.backup \
    /opt/infra/terraform.tfvars \
    /opt/infra/ansible/inventory.ini \
    /opt/infra/ansible/.vault_pass \
    /opt/infra/ansible/group_vars/all.yml
