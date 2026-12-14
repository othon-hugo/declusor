#!/bin/bash
# -----------------------------------------------------------------------------
# Identifies writable and world-writable files and directories that may allow
# unauthorized modification or privilege escalation.
# -----------------------------------------------------------------------------

# Writable Files (excluding current user and pseudo-filesystems)
run_safe_find -writable ! -user "$CURRENT_USER" -type f | format_perms | column -t -s ';' | label "Writable Files"

# World-Writable Files (catches o+w files like /etc/passwd even when auditing as root)
run_safe_find -type f -perm -0002 | format_perms | column -t -s ';' | label "World-Writable Files"

# Writable Directories (maxdepth 3, excluding pseudo-filesystems)
run_safe_find -maxdepth 3 -type d -writable | format_perms | column -t -s ';' | label "Writable Directories"

# World-Writable Directories Without Sticky Bit (excluding pseudo-filesystems)
run_safe_find -type d -perm -0002 ! -perm -1000 | format_perms | column -t -s ';' | label "World-Writable Directories (No Sticky Bit)"
