"""Immutable domain value objects for M x N implant and transport compatibility."""

from dataclasses import dataclass

from declusor import config

type TargetRuntimeId = config.TargetRuntime | str


def _is_canonical_token(value: object) -> bool:
    """Return True when ``value`` is a non-empty string with no surrounding whitespace."""

    return isinstance(value, str) and bool(value.strip()) and value == value.strip()


@dataclass(frozen=True)
class TransportCapabilities:
    """Declarative capability descriptor for a wire transport extension."""

    supported_runtimes: frozenset[str]
    """Target runtime identifiers for which this transport can render a client connector."""

    binary_safe: bool = True
    """Whether the wire channel preserves arbitrary raw binary bytes without corruption."""

    supports_socket_upgrade: bool = True
    """Whether the client connector can wrap an already-connected socket in STAGED mode."""

    def __post_init__(self) -> None:
        """Enforce fail-fast invariants on declared transport capabilities."""

        if (
            not isinstance(self.supported_runtimes, frozenset)
            or not self.supported_runtimes
            or not all(_is_canonical_token(rt) for rt in self.supported_runtimes)
        ):
            raise ValueError("TransportCapabilities.supported_runtimes must be a non-empty frozenset of canonical strings.")

        if not isinstance(self.binary_safe, bool):
            raise TypeError("TransportCapabilities.binary_safe must be a bool.")

        if not isinstance(self.supports_socket_upgrade, bool):
            raise TypeError("TransportCapabilities.supports_socket_upgrade must be a bool.")


@dataclass(frozen=True)
class ImplantCapabilities:
    """Declarative capability descriptor for a client implant extension."""

    target_runtime: str
    """Target runtime environment required by this implant (e.g. 'python', 'bash')."""

    supported_launcher_kinds: frozenset[config.LauncherKind]
    """Launcher delivery strategies supported by this implant (STAGED, STAGELESS)."""

    supported_transports: frozenset[str] | None = None
    """Optional allowlist of transport names; None means any compatible transport is accepted."""

    requires_binary_stream: bool = False
    """Whether the implant protocol requires a binary-safe wire channel."""

    def __post_init__(self) -> None:
        """Enforce fail-fast invariants on declared implant capabilities."""

        if not _is_canonical_token(self.target_runtime):
            raise ValueError("ImplantCapabilities.target_runtime must be a non-empty string without surrounding whitespace.")

        if (
            not isinstance(self.supported_launcher_kinds, frozenset)
            or not self.supported_launcher_kinds
            or not all(isinstance(kind, config.LauncherKind) for kind in self.supported_launcher_kinds)
        ):
            raise ValueError("ImplantCapabilities.supported_launcher_kinds must be a non-empty frozenset of LauncherKind.")

        if self.supported_transports is not None and (
            not isinstance(self.supported_transports, frozenset)
            or not self.supported_transports
            or not all(_is_canonical_token(t) for t in self.supported_transports)
        ):
            raise ValueError("ImplantCapabilities.supported_transports must be None or a non-empty frozenset of canonical strings.")

        if not isinstance(self.requires_binary_stream, bool):
            raise TypeError("ImplantCapabilities.requires_binary_stream must be a bool.")


@dataclass(frozen=True)
class CompatibilityReport:
    """Structured result of evaluating compatibility between an implant and a transport."""

    implant_name: str
    """Identifier of the evaluated implant extension."""

    transport_name: str
    """Identifier of the evaluated transport extension."""

    reasons: tuple[str, ...] = ()
    """Human-readable incompatibility reasons; empty when the pair is compatible."""

    compatible_transports: tuple[str, ...] = ()
    """Sorted names of discovered transports compatible with the selected implant."""

    compatible_implants: tuple[str, ...] = ()
    """Sorted names of discovered implants compatible with the selected transport."""

    def __post_init__(self) -> None:
        """Enforce non-empty canonical implant and transport identifiers."""

        if not _is_canonical_token(self.implant_name):
            raise ValueError("CompatibilityReport.implant_name must be a non-empty string without surrounding whitespace.")

        if not _is_canonical_token(self.transport_name):
            raise ValueError("CompatibilityReport.transport_name must be a non-empty string without surrounding whitespace.")

    @property
    def is_compatible(self) -> bool:
        """Whether the evaluated implant and transport combination is compatible."""

        return not self.reasons

    def raise_if_incompatible(self) -> None:
        """Raise ``IncompatibleSessionError`` if any incompatibility reason is present."""

        if self.is_compatible:
            return

        raise config.IncompatibleSessionError(
            implant_name=self.implant_name,
            transport_name=self.transport_name,
            reasons=self.reasons,
            compatible_transports=self.compatible_transports,
            compatible_implants=self.compatible_implants,
        )
