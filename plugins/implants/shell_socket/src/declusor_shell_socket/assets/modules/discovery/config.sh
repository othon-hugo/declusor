#!/bin/bash
# -----------------------------------------------------------------------------
# Enumerates sensitive system configurations, identity files, and scheduled
# cron jobs.
# -----------------------------------------------------------------------------

# Sensitive Configuration Paths in /etc
find /etc -maxdepth 2 \( -type f -o -type d \) \( -name 'init*' -o -name 'cron*' -o -name 'anacrontab' -o -name 'sudoers*' -o -name 'exports' -o -name 'fstab' \) 2>/dev/null | format_perms | column -t -s ';' | label "System Configuration Paths"

# Critical Identity & Authentication Files
find /etc/passwd /etc/shadow /etc/group /etc/gshadow /etc/sudoers /etc/sudoers.d /etc/ssh/sshd_config -maxdepth 1 -type f 2>/dev/null | format_perms | column -t -s ';' | label "Critical Identity & Auth Files"

# Scheduled Cron Files
find /var/spool/cron /etc/cron* -type f 2>/dev/null | format_perms | column -t -s ';' | label "Scheduled Cron Files"
