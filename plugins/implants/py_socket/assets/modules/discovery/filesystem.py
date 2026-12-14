# -----------------------------------------------------------------------------
# Inspects user directories and orphaned filesystem entries for general
# environment discovery.
# -----------------------------------------------------------------------------

import os
from contextlib import suppress
from typing import TYPE_CHECKING, List

try:
    import grp
    import pwd
except ImportError:
    grp = None  # type: ignore[assignment]
    pwd = None  # type: ignore[assignment]

if TYPE_CHECKING:
    from default import format_perms_table, label, run_safe_find

home_entries: List[str] = []
for root in ("/home", "/root"):
    if os.path.exists(root):
        home_entries.append(root)
        if os.path.isdir(root):
            with suppress(OSError):
                for entry in sorted(os.listdir(root)):
                    home_entries.append(os.path.join(root, entry))

if home_entries:
    formatted = format_perms_table(home_entries)
    if formatted:
        label("Home Directories", formatted)


def _is_orphaned(path: str) -> bool:
    if pwd is None or grp is None:
        return False
    try:
        st = os.lstat(path)
    except OSError:
        return False
    try:
        pwd.getpwuid(st.st_uid)
    except KeyError:
        return True
    try:
        grp.getgrgid(st.st_gid)
    except KeyError:
        return True
    return False


orphaned = run_safe_find("/", predicate=_is_orphaned)
if orphaned:
    formatted = format_perms_table(orphaned)
    if formatted:
        label("Orphaned Files & Directories", formatted)
