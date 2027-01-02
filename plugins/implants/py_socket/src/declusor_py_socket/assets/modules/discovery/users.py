# -----------------------------------------------------------------------------
# Enumerates local user accounts, active sessions, and privilege group
# memberships.
# -----------------------------------------------------------------------------

import os
from contextlib import suppress
from typing import TYPE_CHECKING, List

if TYPE_CHECKING:
    from default import format_table, get_current_user, label, run_command, run_command_fallbacks

# Current User Identity
identity_lines = [f"User: {get_current_user()}"]
id_out = run_command(["id"])
if id_out:
    identity_lines.append(id_out)
label("Current User Identity", "\n".join(identity_lines))

# Last Logged In Users
lastlog_out = run_command(["lastlog"])
if lastlog_out:
    rows = [line for line in lastlog_out.splitlines()[1:] if "**" not in line and line.strip()]
    if rows:
        label("Last Logged In Users", "\n".join(rows))

# Currently Active Sessions
sessions_out = run_command_fallbacks([["w", "-hs"], ["who"], ["users"]])
if sessions_out:
    label("Active User Sessions", sessions_out)

# Accounts with Interactive Login Shells
_NON_INTERACTIVE = ("nologin", "false", "sync", "halt", "shutdown")
if os.path.isfile("/etc/passwd"):
    with suppress(OSError):
        user_rows: List[List[str]] = []
        with open("/etc/passwd", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                parts = line.rstrip("\r\n").split(":")
                if len(parts) >= 7:
                    shell = parts[6]
                    if shell and not any(shell.endswith(suffix) for suffix in _NON_INTERACTIVE):
                        user_rows.append([parts[0], parts[2], parts[5], shell])
        if user_rows:
            label("Interactive User Accounts", format_table(["User", "UID", "Home", "Shell"], user_rows))

# Privileged Group Memberships
_PRIV_GROUPS = frozenset({"sudo", "wheel", "root", "adm", "docker", "lxd", "disk", "shadow"})
if os.path.isfile("/etc/group"):
    with suppress(OSError):
        group_lines: List[str] = []
        with open("/etc/group", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                parts = line.rstrip("\r\n").split(":")
                if len(parts) >= 4 and parts[0] in _PRIV_GROUPS and parts[3]:
                    group_lines.append(f"{parts[0]}: {parts[3]}")
        if group_lines:
            label("Privileged Group Members", "\n".join(group_lines))
