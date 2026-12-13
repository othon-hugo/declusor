# -----------------------------------------------------------------------------
# Identifies writable and world-writable files and directories that may allow
# unauthorized modification or privilege escalation.
# -----------------------------------------------------------------------------

import os
import stat
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from std import format_perms, label, run_safe_find

_EUID = os.geteuid() if hasattr(os, "geteuid") else -1

writable_files: list[str] = []
world_writable_files: list[str] = []
world_writable_dirs_no_sticky: list[str] = []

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
        if (st.st_mode & stat.S_IWOTH) and not (st.st_mode & stat.S_ISVTX):
            world_writable_dirs_no_sticky.append(path)

if writable_files:
    formatted = format_perms(writable_files)
    if formatted:
        label("Writable Files", formatted)

if world_writable_files:
    formatted_ww = format_perms(world_writable_files)
    if formatted_ww:
        label("World-Writable Files", formatted_ww)

writable_dirs = [
    path
    for path in run_safe_find("/", maxdepth=3)
    if os.path.isdir(path) and not os.path.islink(path) and os.access(path, os.W_OK)
]
if writable_dirs:
    formatted_wd = format_perms(writable_dirs)
    if formatted_wd:
        label("Writable Directories", formatted_wd)

if world_writable_dirs_no_sticky:
    formatted_wwd = format_perms(world_writable_dirs_no_sticky)
    if formatted_wwd:
        label("World-Writable Directories (No Sticky Bit)", formatted_wwd)
