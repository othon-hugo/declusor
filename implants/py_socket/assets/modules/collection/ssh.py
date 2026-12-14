# -----------------------------------------------------------------------------
# Discovers and harvests SSH credentials, keys, configurations, and active
# session material.
# -----------------------------------------------------------------------------

import fnmatch
import os
import re
from contextlib import suppress
from typing import TYPE_CHECKING, List

if TYPE_CHECKING:
    from default import label, run_command, run_safe_find

_KEY_PATTERNS = ("id_rsa", "id_dsa", "id_ecdsa*", "id_ed25519*", "*.pem", "authorized_keys")
_SSH_CFG_RE = re.compile(r"^\s*(Host |HostName|User|IdentityFile|Port|ProxyJump)")


def _is_ssh_key(path: str) -> bool:
    if not os.path.isfile(path):
        return False
    name = os.path.basename(path)
    return any(fnmatch.fnmatch(name, pat) for pat in _KEY_PATTERNS)


key_hits = run_safe_find("/", predicate=_is_ssh_key)
if key_hits:
    label("SSH Keys & Authorized Keys", "\n".join(sorted(set(key_hits))))

cfg_sections: List[str] = []
known_host_sections: List[str] = []

for root in ("/home", "/root", "/etc/ssh"):
    if not os.path.isdir(root):
        continue
    for path in run_safe_find(root, maxdepth=4):
        if not os.path.isfile(path) or not os.access(path, os.R_OK):
            continue
        name = os.path.basename(path)
        if name in ("ssh_config", "config"):
            with suppress(OSError):
                with open(path, encoding="utf-8", errors="replace") as fh:
                    matches = [line.rstrip("\r\n") for line in fh if _SSH_CFG_RE.match(line)]
                if matches:
                    cfg_sections.append("[{}]\n{}".format(path, "\n".join(matches)))
        elif name == "known_hosts":
            with suppress(OSError):
                hosts = set()
                with open(path, encoding="utf-8", errors="replace") as fh:
                    for line in fh:
                        parts = line.split()
                        if parts:
                            hosts.add(parts[0].split(",", 1)[0])
                if hosts:
                    known_host_sections.append("[{}]\n{}".format(path, "\n".join(sorted(hosts))))

if cfg_sections:
    label("SSH Client Configurations", "\n".join(cfg_sections))

if known_host_sections:
    label("SSH Known Hosts", "\n".join(known_host_sections))

ssh_sock = os.environ.get("SSH_AUTH_SOCK", "")
if ssh_sock and os.path.exists(ssh_sock):
    agent_lines = [f"Socket: {ssh_sock}"]
    keys_out = run_command(["ssh-add", "-l"])
    if keys_out:
        agent_lines.append(keys_out)
    label("Active SSH Agent", "\n".join(agent_lines))
