"""Canonical domain exception and warning hierarchy for Declusor."""

from pathlib import Path


class DeclusorException(Exception):
    """Root base exception for all errors raised across Declusor.

    All custom domain exceptions inherit from this class, enabling higher
    layers to catch any framework error using a single unified type.
    """


class DeclusorWarning(Warning):
    """Root base warning for non-fatal diagnostic messages in Declusor."""

    def __init__(self, description: str, /) -> None:
        """Initialize warning with diagnostic description."""

        self.description = description

        super().__init__(self.description)


class ConnectionError(DeclusorException):
    """Raised when an operation on a network connection or transport fails."""


class ConnectionClosed(ConnectionError):
    """Raised when the remote peer gracefully closes or terminates the connection unexpectedly."""

    def __init__(self, message: str = "Connection is closed.", *, peer_address: str | None = None) -> None:
        """Initialize connection closed exception with optional peer address."""

        self.peer_address = peer_address

        super().__init__(message)


class ConnectionTimeoutError(ConnectionError):
    """Raised when a socket read, write, or handshake operation times out."""

    def __init__(
        self,
        message: str,
        *,
        timeout: float | None = None,
        operation: str | None = None,
    ) -> None:
        """Initialize timeout error with operation context and timeout duration."""

        self.timeout = timeout
        self.operation = operation

        super().__init__(message)


class ConnectionHandshakeError(ConnectionError):
    """Raised when the client session initialization handshake or ACK validation fails."""

    def __init__(
        self,
        message: str = "Handshake failed.",
        *,
        expected_ack: bytes | None = None,
        received_ack: bytes | None = None,
    ) -> None:
        """Initialize handshake error with expected and received ACK tokens."""

        self.expected_ack = expected_ack
        self.received_ack = received_ack

        super().__init__(message)


class StorageError(DeclusorException):
    """Base exception for file, directory, or asset storage operations."""

    def __init__(self, message: str, *, path: str | Path | None = None) -> None:
        """Initialize storage error with optional file/directory path context."""

        self.path = Path(path) if path is not None else None

        super().__init__(message)


class InvalidOperation(DeclusorException):
    """Raised when an invalid command operation is requested in the current session."""

    def __init__(self, description: str, /) -> None:
        """Initialize invalid operation with failure description."""

        self.description = description

        super().__init__(f"invalid operation: {self.description}")


class IncompatibleSessionError(InvalidOperation):
    """Raised when the selected implant, transport, and launcher kind cannot be composed."""

    def __init__(
        self,
        *,
        implant_name: str,
        transport_name: str,
        reasons: tuple[str, ...],
        compatible_transports: tuple[str, ...] = (),
        compatible_implants: tuple[str, ...] = (),
    ) -> None:
        """Initialize incompatibility error with structured reasons and actionable alternatives.

        Args:
            implant_name: Name of the selected implant extension.
            transport_name: Name of the selected transport extension.
            reasons: Human-readable incompatibility reason messages.
            compatible_transports: Names of transports compatible with the selected implant.
            compatible_implants: Names of implants compatible with the selected transport.
        """

        self.implant_name = implant_name
        self.transport_name = transport_name
        self.reasons = tuple(reasons)
        self.compatible_transports = tuple(sorted(compatible_transports))
        self.compatible_implants = tuple(sorted(compatible_implants))

        parts = list(self.reasons) if self.reasons else [f"Implant {implant_name!r} is incompatible with transport {transport_name!r}."]

        if self.compatible_transports:
            transports_list = ", ".join(repr(name) for name in self.compatible_transports)
            parts.append(f"Compatible transports for {implant_name!r}: {transports_list}.")

        if self.compatible_implants:
            implants_list = ", ".join(repr(name) for name in self.compatible_implants)
            parts.append(f"Compatible implants for {transport_name!r}: {implants_list}.")

        if self.compatible_transports and self.compatible_implants:
            parts.append(f"Try '-t {self.compatible_transports[0]}' or '-i {self.compatible_implants[0]}'.")
        elif self.compatible_transports:
            parts.append(f"Try '-t {self.compatible_transports[0]}'.")
        elif self.compatible_implants:
            parts.append(f"Try '-i {self.compatible_implants[0]}'.")

        super().__init__(" ".join(parts))


class StorageValidationError(StorageError):
    """Raised when a storage path or file invariant is violated."""

    def __init__(self, message: str, *, path: str | Path | None = None) -> None:
        """Initialize storage validation error with failure message and optional path context."""

        self.description = message

        super().__init__(message, path=path)


class CommandError(DeclusorException):
    """Raised when a command fails to prepare, validate, or execute."""

    def __init__(self, description: str, /, *, command_name: str | None = None) -> None:
        """Initialize command error with description and optional command identifier."""

        self.description = description
        self.command_name = command_name

        super().__init__(f"command error: {self.description}")


class CommandValidationError(CommandError):
    """Raised when command input parameters or DTO invariants are violated."""

    def __init__(
        self,
        description: str,
        /,
        *,
        field: str | None = None,
        value: object = None,
        command_name: str | None = None,
    ) -> None:
        """Initialize command validation error with field and value context."""

        self.field = field
        self.value = value

        super().__init__(description, command_name=command_name)


class ParserError(DeclusorException):
    """Raised when command-line argument parsing or configuration validation fails."""


class RouterError(DeclusorException):
    """Raised when a route cannot be found or is invalid in the route table."""

    def __init__(self, route: str, description: str | None = None) -> None:
        """Initialize router error with route identifier and optional description."""

        self.route = route
        self.description = description

        msg = f"invalid route: {route!r}" + (f" ({description})" if description else "")

        super().__init__(msg)


class DuplicateRouteError(RouterError):
    """Raised when attempting to register a route that already exists in the route table."""

    def __init__(self, route: str, description: str = "route already exists.") -> None:
        """Initialize duplicate route error with route identifier and description."""

        super().__init__(route, description)


class ImplantError(DeclusorException):
    """Base exception for client implant discovery, loading, and runtime errors."""

    def __init__(self, message: str, *, implant_name: str | None = None) -> None:
        """Initialize implant error with failure message and optional implant name."""

        self.implant_name = implant_name

        super().__init__(message)


class ImplantNotFoundError(ImplantError):
    """Raised when a requested client implant is not registered or discovered."""

    def __init__(
        self,
        implant_name: str,
        available_implants: tuple[str, ...] | list[str] = (),
        message: str | None = None,
    ) -> None:
        """Initialize implant not found error with available implants context."""

        self.available_implants = tuple(available_implants)
        available_str = ", ".join(repr(k) for k in sorted(self.available_implants)) or "none"
        msg = message or f"Unknown implant {implant_name!r}. Available implants: {available_str}"

        super().__init__(msg, implant_name=implant_name)


class ImplantValidationError(ImplantError):
    """Raised when a candidate implant fails contract validation during discovery or registration."""

    def __init__(
        self,
        message: str,
        *,
        implant_name: str | None = None,
        candidate: type | None = None,
    ) -> None:
        """Initialize implant validation error with candidate type context."""

        self.candidate = candidate

        super().__init__(message, implant_name=implant_name)


class LauncherDeliveryError(ImplantError):
    """Raised when rendering or writing a client launcher script delivery envelope fails."""

    def __init__(
        self,
        message: str,
        *,
        output_path: Path | str | None = None,
        implant_name: str | None = None,
    ) -> None:
        """Initialize launcher delivery error with destination path context."""

        self.output_path = Path(output_path) if output_path is not None else None

        super().__init__(message, implant_name=implant_name)


class TransportError(DeclusorException):
    """Base exception for transport extension discovery, loading, and validation errors."""

    def __init__(self, message: str, *, transport_name: str | None = None) -> None:
        """Initialize transport error with failure message and optional transport name."""

        self.transport_name = transport_name

        super().__init__(message)


class TransportNotFoundError(TransportError):
    """Raised when a requested transport extension is not registered or discovered."""

    def __init__(
        self,
        transport_name: str,
        available_transports: tuple[str, ...] | list[str] = (),
        message: str | None = None,
    ) -> None:
        """Initialize transport not found error with available transports context."""

        self.available_transports = tuple(available_transports)
        available_str = ", ".join(repr(k) for k in sorted(self.available_transports)) or "none"
        msg = message or f"Unknown transport {transport_name!r}. Available transports: {available_str}"

        super().__init__(msg, transport_name=transport_name)


class TransportValidationError(TransportError):
    """Raised when a candidate transport fails contract validation during discovery or registration."""

    def __init__(
        self,
        message: str,
        *,
        transport_name: str | None = None,
        candidate: type | None = None,
    ) -> None:
        """Initialize transport validation error with candidate type context."""

        self.candidate = candidate

        super().__init__(message, transport_name=transport_name)


class ExtensionRegistrationError(DeclusorException):
    """Raised when registering an extension fails due to duplicate or conflicting state."""

    def __init__(self, message: str, *, extension_name: str | None = None) -> None:
        """Initialize registration error with optional extension identifier."""

        self.extension_name = extension_name

        super().__init__(message)


class ContractVersionMismatchError(DeclusorException):
    """Raised when an extension declares an unsupported contract API version."""

    def __init__(
        self,
        *,
        extension_name: str,
        declared_version: object,
        expected_version: int = 1,
    ) -> None:
        """Initialize contract version mismatch error with version context."""

        self.extension_name = extension_name
        self.declared_version = declared_version
        self.expected_version = expected_version

        super().__init__(
            f"Extension {extension_name!r} targets contract API version {declared_version!r}, "
            f"but this Declusor runtime requires version {expected_version}."
        )


class PromptError(DeclusorException):
    """Raised when an interactive prompt command or argument is invalid or malformed."""

    def __init__(self, argument: str, description: str | None = None) -> None:
        """Initialize prompt error with argument token and optional description."""

        self.argument = argument
        self.description = description

        msg = f"invalid argument: {argument!r}" + (f" ({description})" if description else "")

        super().__init__(msg)
