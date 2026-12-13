# -----------------------------------------------------------------------------
# Identifies binaries granted elevated kernel capabilities.
# -----------------------------------------------------------------------------

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from std import have, label, run_command

if have("getcap"):
    cap_out = run_command(["getcap", "-r", "/"])
    if cap_out:
        label("Elevated File Capabilities", cap_out)
