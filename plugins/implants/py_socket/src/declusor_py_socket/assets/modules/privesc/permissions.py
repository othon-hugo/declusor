# -----------------------------------------------------------------------------
# Identifies writable and world-writable files and directories that may allow
# unauthorized modification or privilege escalation.
# -----------------------------------------------------------------------------

import os
import stat
from typing import TYPE_CHECKING, List

if TYPE_CHECKING:
    from default import format_perms_table, label, run_safe_find

_EUID = os.geteuid() if hasattr(os, "geteuid") else -1

writable_files: List[str] = []
world_writable_files: List[str] = []
writable_dirs: List[str] = []
world_writable_dirs_no_sticky: List[str] = []

for path in run_safe_find("/"):
    try:
        st = os.lstat(path)
    except OSError:
        continue

    if stat.S_ISREG(st.st_mode):
        if st.st_mode & stat.S_IWOTH:
            world_writable_files.append(path)
        if _EUID != -1 and st.st_uid != _EUID and os.access(path, os.W_OK):
            writable_files.append(path)
    elif stat.S_ISDIR(st.st_mode):
        if path.count(os.sep) <= 3 and os.access(path, os.W_OK):
            writable_dirs.append(path)
        if (st.st_mode & stat.S_IWOTH) and not (st.st_mode & stat.S_ISVTX):
            world_writable_dirs_no_sticky.append(path)

if writable_files:
    formatted = format_perms_table(writable_files)
    if formatted:
        label("Writable Files", formatted)

if world_writable_files:
    formatted_ww = format_perms_table(world_writable_files)
    if formatted_ww:
        label("World-Writable Files", formatted_ww)

if writable_dirs:
    formatted_wd = format_perms_table(writable_dirs)
    if formatted_wd:
        label("Writable Directories", formatted_wd)

if world_writable_dirs_no_sticky:
    formatted_wwd = format_perms_table(world_writable_dirs_no_sticky)
    if formatted_wwd:
        label("World-Writable Directories (No Sticky Bit)", formatted_wwd)
