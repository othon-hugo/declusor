# -----------------------------------------------------------------------------
# Searches user directories for exposed keys, tokens, and credential artifacts.
# -----------------------------------------------------------------------------

import fnmatch
import os
from typing import TYPE_CHECKING, List

if TYPE_CHECKING:
    from default import format_perms_table, label, run_safe_find

_PATTERNS = (
    "authorized_keys",
    "*id_dsa*",
    "*id_ecdsa*",
    "*id_ed25519*",
    "*id_rsa*",
    "*.key",
    "*.pub",
    ".env",
    ".git-credentials",
)


def _matches_credential(path: str) -> bool:
    if not os.path.isfile(path):
        return False
    name = os.path.basename(path)
    return any(fnmatch.fnmatch(name, pat) for pat in _PATTERNS)


hits: List[str] = []
for root in ("/home", "/root"):
    if os.path.isdir(root):
        hits.extend(run_safe_find(root, predicate=_matches_credential))

if hits:
    formatted = format_perms_table(sorted(set(hits)))
    if formatted:
        label("Key & Credential Artifacts", formatted)
