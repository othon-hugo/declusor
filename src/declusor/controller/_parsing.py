"""Shared typed argument parsing helper deriving definitions from TypedDict schemas."""

from declusor import contract, util


def parse_typed_arguments[T: contract.ControllerArguments](
    req: contract.IControllerRequest[T],
    schema: type[T],
    /,
) -> T:
    """Parse controller request arguments using cached field annotations of ``schema``.

    Args:
        req: Incoming controller request containing the raw command argument line.
        schema: TypedDict subclass declaring expected argument names and types.

    Returns:
        Parsed and typed argument dictionary conforming to ``schema``.

    Raises:
        config.ParserError: If required arguments are missing, invalid, or unexpected.
    """

    definitions = util.extract_argument_definitions(schema)
    parsed, _ = req.parse_arguments(definitions, allow_unknown=False)

    return parsed
