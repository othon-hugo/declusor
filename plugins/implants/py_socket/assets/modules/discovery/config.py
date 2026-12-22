# -----------------------------------------------------------------------------
# Enumerates sensitive system configurations, identity files, and scheduled
# cron jobs.
# -----------------------------------------------------------------------------

import fnmatch
import glob
import os
from contextlib import suppress
from typing import TYPE_CHECKING, List

if TYPE_CHECKING:
    from default import format_perms_table, label, run_safe_find

_ETC_PATTERNS = ("init*", "cron*", "anacrontab", "sudoers*", "exports", "fstab")

etc_hits: List[str] = []
for path in run_safe_find("/etc", maxdepth=2):
    name = os.path.basename(path)
    if any(fnmatch.fnmatch(name, pat) for pat in _ETC_PATTERNS):
        etc_hits.append(path)

if etc_hits:
    formatted = format_perms_table(sorted(set(etc_hits)))
    if formatted:
        label("System Configuration Paths", formatted)

_ID_CANDIDATES = (
    "/etc/passwd",
    "/etc/shadow",
    "/etc/group",
    "/etc/gshadow",
    "/etc/sudoers",
    "/etc/sudoers.d",
    "/etc/ssh/sshd_config",
)
id_hits: List[str] = []
for candidate in _ID_CANDIDATES:
    if os.path.isfile(candidate):
        id_hits.append(candidate)
    elif os.path.isdir(candidate):
        with suppress(OSError):
            for entry in sorted(os.listdir(candidate)):
                full = os.path.join(candidate, entry)
                if os.path.isfile(full):
                    id_hits.append(full)

if id_hits:
    formatted = format_perms_table(sorted(set(id_hits)))
    if formatted:
        label("Critical Identity & Auth Files", formatted)

cron_hits: List[str] = []
cron_roots = ["/var/spool/cron"] + glob.glob("/etc/cron*")
for root in cron_roots:
    if os.path.isfile(root):
        cron_hits.append(root)
    elif os.path.isdir(root):
        for path in run_safe_find(root):
            if os.path.isfile(path):
                cron_hits.append(path)

if cron_hits:
    formatted = format_perms_table(sorted(set(cron_hits)))
    if formatted:
        label("Scheduled Cron Files", formatted)
