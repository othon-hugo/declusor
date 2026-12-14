# -----------------------------------------------------------------------------
# Locates web browser artifacts and profile data for credential extraction and
# analysis.
# -----------------------------------------------------------------------------

import os
from typing import TYPE_CHECKING, List, Set

if TYPE_CHECKING:
    from default import label, run_safe_find

_MOZILLA_FILES = frozenset({"logins.json", "key4.db", "cert9.db", "places.sqlite", "cookies.sqlite"})
_CHROMIUM_DIRS = ("/google-chrome/", "/chromium/", "/BraveSoftware/", "/microsoft-edge/", "/vivaldi/")
_CHROMIUM_FILES = frozenset({"Login Data", "History", "Cookies", "Local State"})

_roots: List[str] = []
for candidate in ("/home", "/root", os.environ.get("HOME", "")):
    if candidate and os.path.isdir(candidate) and candidate not in _roots:
        _roots.append(candidate)

mozilla_hits: Set[str] = set()
chromium_hits: Set[str] = set()

for root in _roots:
    for path in run_safe_find(root, maxdepth=5):
        if not os.path.isfile(path):
            continue
        name = os.path.basename(path)
        if name in _MOZILLA_FILES:
            mozilla_hits.add(path)
        if name in _CHROMIUM_FILES and any(marker in path for marker in _CHROMIUM_DIRS):
            chromium_hits.add(path)

if mozilla_hits:
    label("Mozilla Profile Artifacts", "\n".join(sorted(mozilla_hits)))

if chromium_hits:
    label("Chromium Profile Artifacts", "\n".join(sorted(chromium_hits)))
