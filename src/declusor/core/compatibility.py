"""Unified M x N session compatibility evaluator and discovery helpers."""

from typing import TYPE_CHECKING

from declusor import config, contract, util

if TYPE_CHECKING:
    from .implant import ImplantRegistry
    from .transport import TransportRegistry


def evaluate_session_compatibility(
    implant_cls: contract.ImplantExtensionType,
    transport_cls: contract.TransportExtensionType,
    /,
    *,
    launcher_kind: config.LauncherKind | None = None,
    implant_manager: "ImplantRegistry | None" = None,
    transport_manager: "TransportRegistry | None" = None,
) -> contract.CompatibilityReport:
    """Evaluate all compatibility invariants between an implant, transport, and launcher kind.

    Args:
        implant_cls: Candidate implant extension class.
        transport_cls: Candidate transport extension class.
        launcher_kind: Optional launcher strategy to validate against both extensions.
        implant_manager: Optional implant registry used to compute compatible implant suggestions.
        transport_manager: Optional transport registry used to compute compatible transport suggestions.

    Returns:
        An immutable ``CompatibilityReport`` detailing compatibility status, reasons, and alternatives.
    """

    reasons = _collect_incompatibility_reasons(implant_cls, transport_cls, launcher_kind=launcher_kind)

    if not reasons:
        return contract.CompatibilityReport(
            implant_name=implant_cls.name,
            transport_name=transport_cls.name,
        )

    compatible_transports = (
        find_compatible_transports(implant_cls, transport_manager, launcher_kind=launcher_kind) if transport_manager is not None else ()
    )
    compatible_implants = find_compatible_implants(transport_cls, implant_manager, launcher_kind=launcher_kind) if implant_manager is not None else ()

    return contract.CompatibilityReport(
        implant_name=implant_cls.name,
        transport_name=transport_cls.name,
        reasons=reasons,
        compatible_transports=compatible_transports,
        compatible_implants=compatible_implants,
    )


def ensure_session_compatibility(
    implant_cls: contract.ImplantExtensionType,
    transport_cls: contract.TransportExtensionType,
    /,
    *,
    launcher_kind: config.LauncherKind | None = None,
    implant_manager: "ImplantRegistry | None" = None,
    transport_manager: "TransportRegistry | None" = None,
) -> None:
    """Validate M x N compatibility and raise ``IncompatibleSessionError`` on any violation."""

    report = evaluate_session_compatibility(
        implant_cls,
        transport_cls,
        launcher_kind=launcher_kind,
        implant_manager=implant_manager,
        transport_manager=transport_manager,
    )
    report.raise_if_incompatible()


def find_compatible_transports(
    implant_cls: contract.ImplantExtensionType,
    transport_registry: "TransportRegistry",
    /,
    *,
    launcher_kind: config.LauncherKind | None = None,
) -> tuple[str, ...]:
    """Return sorted names of registered transports compatible with ``implant_cls``."""

    compatible: list[str] = []

    for name in transport_registry.names():
        candidate = transport_registry.get(name)

        if not _collect_incompatibility_reasons(implant_cls, candidate, launcher_kind=launcher_kind):
            compatible.append(name)

    return tuple(compatible)


def find_compatible_implants(
    transport_cls: contract.TransportExtensionType,
    implant_registry: "ImplantRegistry",
    /,
    *,
    launcher_kind: config.LauncherKind | None = None,
) -> tuple[str, ...]:
    """Return sorted names of registered implants compatible with ``transport_cls``."""

    compatible: list[str] = []

    for name in implant_registry.names():
        candidate = implant_registry.get(name)

        if not _collect_incompatibility_reasons(candidate, transport_cls, launcher_kind=launcher_kind):
            compatible.append(name)

    return tuple(compatible)


def _collect_incompatibility_reasons(
    implant_cls: contract.ImplantExtensionType,
    transport_cls: contract.TransportExtensionType,
    /,
    *,
    launcher_kind: config.LauncherKind | None = None,
) -> tuple[str, ...]:
    """Collect all structured incompatibility reasons for the given pair."""

    implant_caps = implant_cls.capabilities()
    transport_caps = transport_cls.capabilities()
    reasons: list[str] = []

    if implant_caps.supported_transports is not None and transport_cls.name not in implant_caps.supported_transports:
        allowed = util.format_choices(implant_caps.supported_transports)
        reasons.append(f"Implant {implant_cls.name!r} does not support transport {transport_cls.name!r} (allowed transports: {allowed}).")

    if implant_caps.target_runtime not in transport_caps.supported_runtimes:
        supported = util.format_choices(transport_caps.supported_runtimes)
        reasons.append(
            f"Transport {transport_cls.name!r} does not support implant {implant_cls.name!r} "
            f"(target runtime {implant_caps.target_runtime!r}; transport supports: {supported})."
        )

    if implant_caps.requires_binary_stream and not transport_caps.binary_safe:
        reasons.append(f"Implant {implant_cls.name!r} requires a binary-safe stream, which transport {transport_cls.name!r} does not guarantee.")

    if launcher_kind is not None:
        if launcher_kind not in implant_caps.supported_launcher_kinds:
            supported_kinds = util.format_choices(k.value for k in implant_caps.supported_launcher_kinds)
            reasons.append(f"Implant {implant_cls.name!r} does not support launcher kind {launcher_kind.value!r} (supported: {supported_kinds}).")

        if launcher_kind is config.LauncherKind.STAGED and not transport_caps.supports_socket_upgrade:
            hint = " (use '-K stageless' instead)" if config.LauncherKind.STAGELESS in implant_caps.supported_launcher_kinds else ""
            reasons.append(f"Transport {transport_cls.name!r} does not support socket upgrade required for staged delivery{hint}.")
    elif not any(kind is not config.LauncherKind.STAGED or transport_caps.supports_socket_upgrade for kind in implant_caps.supported_launcher_kinds):
        reasons.append(
            f"Implant {implant_cls.name!r} only supports staged delivery, but transport {transport_cls.name!r} does not support socket upgrade."
        )

    return tuple(reasons)
