# -----------------------------------------------------------------------------
# Detects execution and library hijacking vectors in PATH directories, shell
# startup scripts, and dynamic linker configurations.
# -----------------------------------------------------------------------------

import os
import stat
from typing import TYPE_CHECKING, List

if TYPE_CHECKING:
    from default import format_perms_table, label, run_safe_find

_CONFIG_ROOTS = (
    "/etc/profile",
    "/etc/profile.d",
    "/etc/bash.bashrc",
    "/etc/environment",
    "/etc/ld.so.conf",
    "/etc/ld.so.conf.d",
)


def _is_writable_file(path: str) -> bool:
    try:
        st = os.lstat(path)
    except OSError:
        return False
    if not stat.S_ISREG(st.st_mode):
        return False
    return os.access(path, os.W_OK) or bool(st.st_mode & stat.S_IWOTH)


cfg_hits: List[str] = []
for root in _CONFIG_ROOTS:
    if os.path.isfile(root) and _is_writable_file(root):
        cfg_hits.append(root)
    elif os.path.isdir(root):
        cfg_hits.extend(run_safe_find(root, predicate=_is_writable_file))

if cfg_hits:
    formatted_cfg = format_perms_table(sorted(set(cfg_hits)))
    if formatted_cfg:
        label("Writable Startup & Linker Configs", formatted_cfg)

writable_path_dirs: List[str] = []
for entry in sorted(set(os.environ.get("PATH", "").split(os.pathsep))):
    if entry and os.path.isdir(entry) and os.access(entry, os.W_OK):
        writable_path_dirs.append(entry)

if writable_path_dirs:
    formatted_path = format_perms_table(writable_path_dirs)
    if formatted_path:
        label("Writable PATH Directories", formatted_path)
