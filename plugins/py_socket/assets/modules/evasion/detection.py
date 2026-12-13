# -----------------------------------------------------------------------------
# Detects security monitoring agents, endpoint protection software, and
# defensive telemetry.
# -----------------------------------------------------------------------------

import os
import re
from contextlib import suppress
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from std import have, label, list_processes, run_command, run_safe_find

_EDR_RE = re.compile(
    r"(carbon|crowdstrike|cylance|sentinel|defender|symantec|mcafee|kaspersky|"
    r"sophos|trendmicro|eset|bitdefender|fireeye|tanium|cb-defense|falcon|"
    r"elastic|auditd|sysmon|falco|ossec|wazuh)",
    re.IGNORECASE,
)
_SEC_NAME_TOKENS = ("agent", "sensor", "falcon", "defender", "audit")

# Active Security Processes
proc_hits = [line for line in list_processes().splitlines() if _EDR_RE.search(line)]
if proc_hits:
    label("Active Security & Monitoring Processes", "\n".join(proc_hits))

# Loaded Kernel Modules
lsmod_out = run_command(["lsmod"])
if lsmod_out:
    mod_hits = [line for line in lsmod_out.splitlines() if _EDR_RE.search(line)]
    if mod_hits:
        label("Security Kernel Modules", "\n".join(mod_hits))

# Security Agent Directories & Configurations
cfg_hits: list[str] = []
for root in ("/etc", "/opt", "/usr/local", "/var/ossec"):
    if not os.path.isdir(root):
        continue
    for path in run_safe_find(root, maxdepth=2):
        name = os.path.basename(path).lower()
        if any(tok in name for tok in _SEC_NAME_TOKENS) and _EDR_RE.search(path):
            cfg_hits.append(path)

if cfg_hits:
    label("Security Configuration Artifacts", "\n".join(sorted(set(cfg_hits))))

# Mandatory Access Control & Auditing Status
mac_lines: list[str] = []
if have("getenforce"):
    se_out = run_command(["getenforce"])
    if se_out:
        mac_lines.append(f"SELinux:  {se_out}")
elif os.path.isfile("/sys/fs/selinux/enforce"):
    with suppress(OSError):
        with open("/sys/fs/selinux/enforce", encoding="utf-8", errors="replace") as fh:
            mac_lines.append(f"SELinux:  enforce={fh.read().strip()}")

if have("aa-status"):
    if run_command(["aa-status", "--enabled"]) == "" and os.path.exists("/sys/module/apparmor/parameters/enabled"):
        with suppress(OSError):
            with open("/sys/module/apparmor/parameters/enabled", encoding="utf-8", errors="replace") as fh:
                mac_lines.append(f"AppArmor: {fh.read().strip()}")
elif os.path.isfile("/sys/module/apparmor/parameters/enabled"):
    with suppress(OSError):
        with open("/sys/module/apparmor/parameters/enabled", encoding="utf-8", errors="replace") as fh:
            mac_lines.append(f"AppArmor: {fh.read().strip()}")

if mac_lines:
    label("Mandatory Access Control Status", "\n".join(mac_lines))
