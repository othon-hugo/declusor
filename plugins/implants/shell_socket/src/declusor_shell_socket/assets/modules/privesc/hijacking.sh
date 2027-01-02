#!/bin/bash
# -----------------------------------------------------------------------------
# Detects execution and library hijacking vectors in PATH directories, shell
# startup scripts, and dynamic linker configurations.
# -----------------------------------------------------------------------------

# Writable Startup & Dynamic Linker Configs
find /etc/profile /etc/profile.d /etc/bash.bashrc /etc/environment /etc/ld.so.conf /etc/ld.so.conf.d -type f \( -writable -o -perm -0002 \) 2>/dev/null | format_perms | column -t -s ';' | label "Writable Startup & Linker Configs"

# Writable PATH Directories
printf '%s\n' "${PATH//:/$'\n'}" | sort -u | while IFS= read -r dir; do [ -d "$dir" ] && [ -w "$dir" ] && printf '%s\n' "$dir"; done | format_perms | column -t -s ';' | label "Writable PATH Directories"
