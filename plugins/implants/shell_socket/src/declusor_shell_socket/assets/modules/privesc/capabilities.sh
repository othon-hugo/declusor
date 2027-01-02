#!/bin/bash
# -----------------------------------------------------------------------------
# Identifies binaries granted elevated kernel capabilities.
# -----------------------------------------------------------------------------

# Binaries with Linux Capabilities
if have getcap; then
    getcap -r / 2>/dev/null | label "Elevated File Capabilities"
fi
