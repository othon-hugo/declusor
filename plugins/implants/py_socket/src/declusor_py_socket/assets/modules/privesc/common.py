# -----------------------------------------------------------------------------
# Audits the host for common privilege escalation vectors and security
# misconfigurations.
# -----------------------------------------------------------------------------

import os
import platform
import re
from typing import TYPE_CHECKING, List

if TYPE_CHECKING:
    from default import have, label, run_command

lines: List[str] = ["Kernel Version: {}".format(platform.release())]

for critical_path, msg in (
    ("/etc/passwd", "[!] CRITICAL: /etc/passwd is writable"),
    ("/etc/shadow", "[!] CRITICAL: /etc/shadow is writable"),
    ("/etc/sudoers", "[!] CRITICAL: /etc/sudoers is writable"),
    ("/var/run/docker.sock", "[!] CRITICAL: Docker socket (/var/run/docker.sock) is writable"),
):
    if os.path.exists(critical_path) and os.access(critical_path, os.W_OK):
        lines.append(msg)

# Check high-risk group memberships
id_out = run_command(["id"])
for grp_name in ("docker", "lxd", "lxc", "disk", "shadow", "adm", "wheel", "sudo"):
    if re.search(r"\b" + re.escape(grp_name) + r"\b", id_out):
        lines.append("[!] Member of privileged group: {}".format(grp_name))

# Non-interactive sudo privileges
if have("sudo"):
    sudo_out = run_command(["sudo", "-n", "-l"])
    if sudo_out:
        lines.append(sudo_out)

label("Privilege Escalation Vectors", "\n".join(lines))
