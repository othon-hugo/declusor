"""Neutral status envelope protocol helpers shared between commands and implants."""

from declusor import util

STATUS_OK_PREFIX = util.STATUS_OK_PREFIX
"""Prefix marking a successful ``OK:<payload>`` status envelope line."""

STATUS_ERR_PREFIX = util.STATUS_ERR_PREFIX
"""Prefix marking a failed ``ERR:<reason>`` status envelope line."""

format_status_ok = util.format_status_ok
format_status_error = util.format_status_error
parse_status_envelope = util.parse_status_envelope

__all__ = [
    "STATUS_ERR_PREFIX",
    "STATUS_OK_PREFIX",
    "format_status_error",
    "format_status_ok",
    "parse_status_envelope",
]
