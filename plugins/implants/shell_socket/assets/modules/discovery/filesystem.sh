#!/bin/bash
# -----------------------------------------------------------------------------
# Inspects user directories and orphaned filesystem entries for general
# environment discovery.
# -----------------------------------------------------------------------------

# Home Directories
find /home /root -maxdepth 1 2>/dev/null | format_perms | column -t -s ';' | label "Home Directories"

# Orphaned Files & Directories (excluding pseudo-filesystems)
run_safe_find \( -nouser -o -nogroup \) | format_perms | column -t -s ';' | label "Orphaned Files & Directories"
