#!/bin/bash
# -----------------------------------------------------------------------------
# Audits the host for common privilege escalation vectors and security
# misconfigurations.
# -----------------------------------------------------------------------------

(
    printf 'Kernel Version: %s\n' "$(uname -r 2>/dev/null)"

    [ -w "/etc/passwd" ] && printf '[!] CRITICAL: /etc/passwd is writable\n'
    [ -w "/etc/shadow" ] && printf '[!] CRITICAL: /etc/shadow is writable\n'
    [ -w "/etc/sudoers" ] && printf '[!] CRITICAL: /etc/sudoers is writable\n'
    [ -w "/var/run/docker.sock" ] && printf '[!] CRITICAL: Docker socket (/var/run/docker.sock) is writable\n'

    # Check high-risk group memberships
    id_out="$(id 2>/dev/null)"
    for grp in docker lxd lxc disk shadow adm wheel sudo; do
        if printf '%s' "$id_out" | grep -qw "$grp"; then
            printf '[!] Member of privileged group: %s\n' "$grp"
        fi
    done

    # Non-interactive sudo privileges
    if have sudo; then
        sudo -n -l 2>/dev/null
    fi
) | label "Privilege Escalation Vectors"
