"""Shared typed argument parsing helper deriving definitions from TypedDict schemas."""

from typing import get_type_hints

from declusor import contract


def parse_typed_arguments[T: contract.ControllerArguments](
    req: contract.IControllerRequest[T],
    schema: type[T],
    /,
    *,
    allow_unknown: bool = False,
) -> tuple[T, list[str]]:
    """Parse controller request arguments using the field annotations of ``schema``."""

    definitions: contract.ArgumentDefinitions = get_type_hints(schema)

    return req.parse_arguments(definitions, allow_unknown=allow_unknown)
