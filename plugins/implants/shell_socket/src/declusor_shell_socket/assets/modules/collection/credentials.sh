#!/bin/bash
# -----------------------------------------------------------------------------
# Searches user directories for exposed keys, tokens, and credential artifacts.
# -----------------------------------------------------------------------------

# Key & Credential Files in Home Directories
find /home /root -type f \( -name "authorized_keys" -o -name "*id_dsa*" -o -name "*id_ecdsa*" -o -name "*id_ed25519*" -o -name "*id_rsa*" -o -name "*.key" -o -name "*.pub" -o -name ".env" -o -name ".git-credentials" \) 2>/dev/null | format_perms | column -t -s ';' | label "Key & Credential Artifacts"
