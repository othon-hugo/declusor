# -----------------------------------------------------------------------------
# Audits the host for common privilege escalation vectors and security
# misconfigurations.
# -----------------------------------------------------------------------------

import os
import platform
import re
from contextlib import suppress
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from std import have, label, run_command

lines: list[str] = [f"Kernel Version: {platform.release()}"]

for critical_path, msg in (
    ("/etc/passwd", "[!] CRITICAL: /etc/passwd is writable"),
    ("/etc/shadow", "[!] CRITICAL: /etc/shadow is writable"),
    ("/etc/sudoers", "[!] CRITICAL: /etc/sudoers is writable"),
    ("/var/run/docker.sock", "[!] CRITICAL: Docker socket (/var/run/docker.sock) is writable"),
):
    if os.path.exists(critical_path) and os.access(critical_path, os.W_OK):
        lines.append(msg)

# Check for writable directories in PATH
seen_dirs = set()
for pdir in os.environ.get("PATH", "").split(os.pathsep):
    if pdir and pdir not in seen_dirs and os.path.isdir(pdir) and os.access(pdir, os.W_OK):
        seen_dirs.add(pdir)
        lines.append(f"[!] Writable PATH directory: {pdir}")

# Check high-risk group memberships
id_out = run_command(["id"])
for grp_name in ("docker", "lxd", "lxc", "disk", "shadow", "adm", "wheel", "sudo"):
    if re.search(r"\b" + re.escape(grp_name) + r"\b", id_out):
        lines.append(f"[!] Member of privileged group: {grp_name}")

# Check NFS no_root_squash
if os.path.isfile("/etc/exports") and os.access("/etc/exports", os.R_OK):
    with suppress(OSError):
        with open("/etc/exports", encoding="utf-8", errors="replace") as fh:
            for raw_line in fh:
                stripped = raw_line.strip()
                if stripped and not stripped.startswith("#") and "no_root_squash" in stripped:
                    lines.append(f"[!] NFS no_root_squash export: {stripped}")

# Non-interactive sudo privileges
if have("sudo"):
    sudo_out = run_command(["sudo", "-n", "-l"])
    if sudo_out:
        lines.append(sudo_out)

label("Privilege Escalation Vectors", "\n".join(lines))
