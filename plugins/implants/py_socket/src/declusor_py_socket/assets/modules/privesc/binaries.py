# -----------------------------------------------------------------------------
# Enumerates binaries with SUID/SGID permission bits and highlights high-risk
# GTFOBins candidates for privilege escalation.
# -----------------------------------------------------------------------------

import os
import re
import stat
from typing import TYPE_CHECKING, List

if TYPE_CHECKING:
    from default import format_perms_table, label, run_safe_find

_GTFO_RE = re.compile(
    r"/(nmap|vim|vi|find|bash|sh|dash|zsh|less|more|cp|mv|awk|gawk|mawk|"
    r"python[0-9.]*|perl|ruby|lua|php|tar|zip|gzip|bzip2|env|pkexec|systemctl|"
    r"journalctl|mount|umount|openssl|socat|nc|netcat|curl|wget|gdb|strace|"
    r"ltrace|docker|lxc|capsh|setarch|time|timeout|stdbuf|watch|xargs)$"
)

suid_list: List[str] = []
sgid_list: List[str] = []

for path in run_safe_find("/"):
    try:
        st = os.lstat(path)
    except OSError:
        continue
    if not stat.S_ISREG(st.st_mode):
        continue
    if st.st_mode & stat.S_ISUID:
        suid_list.append(path)
    if st.st_mode & stat.S_ISGID:
        sgid_list.append(path)

if suid_list:
    formatted = format_perms_table(suid_list)
    if formatted:
        label("SUID Binaries", formatted)

    gtfo_hits = [p for p in suid_list if _GTFO_RE.search(p)]
    if gtfo_hits:
        gtfo_formatted = format_perms_table(gtfo_hits)
        if gtfo_formatted:
            label("High-Risk SUID Binaries (GTFOBins)", gtfo_formatted)

if sgid_list:
    formatted_sgid = format_perms_table(sgid_list)
    if formatted_sgid:
        label("SGID Binaries", formatted_sgid)
