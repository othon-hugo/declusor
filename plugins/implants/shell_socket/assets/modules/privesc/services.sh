#!/bin/bash
# -----------------------------------------------------------------------------
# Checks for exploitable service and mount configurations including writable
# systemd units and insecure NFS exports.
# -----------------------------------------------------------------------------

# Writable Systemd Unit Files
find /etc/systemd/system /lib/systemd/system /usr/lib/systemd/system -type f \( -writable -o -perm -0002 \) 2>/dev/null | format_perms | column -t -s ';' | label "Writable Systemd Units"

# Insecure NFS Exports
grep -vE '^[[:space:]]*(#|$)' /etc/exports 2>/dev/null | grep -E 'no_root_squash|insecure' | label "Insecure NFS Exports"
