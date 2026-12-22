"""Zero-dependency plugin scaffolder for Declusor implants and transports."""

from .generator import scaffold_implant, scaffold_transport, validate_plugin_name

__all__ = [
    "scaffold_implant",
    "scaffold_transport",
    "validate_plugin_name",
]
