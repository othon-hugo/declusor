# -----------------------------------------------------------------------------
# Checks for exploitable service and mount configurations including writable
# systemd units and insecure NFS exports.
# -----------------------------------------------------------------------------

import os
from contextlib import suppress
from typing import TYPE_CHECKING, List

if TYPE_CHECKING:
    from default import format_perms_table, is_writable_file, label, run_safe_find

_SYSTEMD_ROOTS = ("/etc/systemd/system", "/lib/systemd/system", "/usr/lib/systemd/system")


unit_hits: List[str] = []
for root in _SYSTEMD_ROOTS:
    if os.path.isdir(root):
        unit_hits.extend(run_safe_find(root, predicate=is_writable_file))

if unit_hits:
    formatted = format_perms_table(sorted(set(unit_hits)))
    if formatted:
        label("Writable Systemd Units", formatted)

if os.path.isfile("/etc/exports"):
    with suppress(OSError):
        nfs_hits: List[str] = []
        with open("/etc/exports", encoding="utf-8", errors="replace") as fh:
            for raw_line in fh:
                stripped = raw_line.strip()
                if stripped and not stripped.startswith("#") and ("no_root_squash" in stripped or "insecure" in stripped):
                    nfs_hits.append(stripped)
        if nfs_hits:
            label("Insecure NFS Exports", "\n".join(nfs_hits))
