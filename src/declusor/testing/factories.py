"""Test double factory helpers and default test configuration builders."""

from collections.abc import Mapping
from pathlib import Path
from typing import overload

from declusor import config, contract, presentation
from declusor.testing import doubles

__all__ = [
    "create_dummy_controller_request",
    "create_dummy_filesystem",
    "create_dummy_implant_config",
    "create_dummy_session_config",
    "create_dummy_transport_config",
    "create_implant_filesystem",
    "make_dummy_implant",
    "make_dummy_transport",
    "create_test_session",
]


def create_test_session(
    connection: contract.IConnection | None = None,
    view: contract.IView | None = None,
    input_source: contract.IInputSource | None = None,
    files: contract.IImplantProcessor | None = None,
) -> contract.SessionContext:
    """Create a SessionContext populated with test doubles by default."""

    return contract.SessionContext(
        connection=connection or doubles.DummyConnection(),
        view=view or doubles.DummyView(),
        input_source=input_source or doubles.DummyInputSource(),
        implant_processor=files or doubles.DummyImplantFileStore(),
    )


def create_dummy_filesystem(root: Path = Path(".")) -> contract.ImplantFilesystem:
    """Create an ImplantFilesystem pointing all directories at ``root``."""

    return contract.ImplantFilesystem(
        root=root,
        assets=root,
        launchers=root,
        modules=root,
        libraries=root,
    )


def create_implant_filesystem(
    root: Path,
    *,
    launchers: Mapping[str, str | bytes] | None = None,
    libraries: Mapping[str, str | bytes] | None = None,
    modules: Mapping[str, str | bytes] | None = None,
) -> contract.ImplantFilesystem:
    """Create an ``assets/`` directory tree populated with optional launcher, library, and module files."""

    assets_dir = root / "assets"
    launchers_dir = assets_dir / "launchers"
    libraries_dir = assets_dir / "libraries"
    modules_dir = assets_dir / "modules"

    for directory in (launchers_dir, libraries_dir, modules_dir):
        directory.mkdir(parents=True, exist_ok=True)

    for target_dir, files in ((launchers_dir, launchers), (libraries_dir, libraries), (modules_dir, modules)):
        if not files:
            continue

        for rel_name, content in files.items():
            dest = target_dir / rel_name
            dest.parent.mkdir(parents=True, exist_ok=True)

            if isinstance(content, bytes):
                dest.write_bytes(content)
            else:
                dest.write_text(content, encoding="utf-8")

    return contract.ImplantFilesystem.from_root(root)


def make_dummy_implant(
    name: str,
    *,
    target_runtime: str = config.TargetRuntime.PYTHON.value,
    routes: contract.RouteTable | None = None,
    supported_launcher_kinds: frozenset[config.LauncherKind] | None = None,
    supported_transports: frozenset[str] | None = None,
    requires_binary_stream: bool = False,
) -> type[doubles.DummyImplant]:
    """Create an isolated ``DummyImplant`` subclass configured declaratively."""

    namespace: dict[str, object] = {
        "name": name,
        "target_runtime": target_runtime,
        "requires_binary_stream": requires_binary_stream,
    }

    if routes is not None:
        namespace["routes"] = routes

    if supported_launcher_kinds is not None:
        namespace["supported_launcher_kinds"] = supported_launcher_kinds

    if supported_transports is not None:
        namespace["supported_transports"] = supported_transports

    return type(f"DummyImplant_{name}", (doubles.DummyImplant,), namespace)


def make_dummy_transport(
    name: str,
    *,
    supported_runtimes: frozenset[str] | None = None,
    binary_safe: bool = True,
    supports_socket_upgrade: bool = True,
) -> type[doubles.DummyTransportExtension]:
    """Create an isolated ``DummyTransportExtension`` subclass configured declaratively."""

    namespace: dict[str, object] = {
        "name": name,
        "binary_safe": binary_safe,
        "supports_socket_upgrade": supports_socket_upgrade,
    }

    if supported_runtimes is not None:
        namespace["supported_runtimes"] = supported_runtimes

    return type(f"DummyTransport_{name}", (doubles.DummyTransportExtension,), namespace)


def create_dummy_implant_config(
    kind: str = "dummy",
    host: str = "127.0.0.1",
    port: int = 9000,
    filesystem: contract.ImplantFilesystem | None = None,
    options: doubles.DummyImplantConfig | None = None,
    mode: config.ExecutionMode = config.DEFAULT_EXECUTION_MODE,
    *,
    timeout: float | None = None,
    connect_host: str | None = None,
    launcher_kind: config.LauncherKind = config.DEFAULT_LAUNCHER_KIND,
    launcher_output_mode: config.LauncherOutputMode = config.DEFAULT_LAUNCHER_OUTPUT_MODE,
    launcher_output_path: Path | None = None,
    launcher_wrapper: str | None = None,
) -> contract.ImplantConfig[doubles.DummyImplantConfig]:
    """Create an ImplantConfig instance for testing."""

    return contract.ImplantConfig(
        kind=kind,
        host=host,
        port=port,
        options=options if options is not None else doubles.DummyImplantConfig(),
        options_type=doubles.DummyImplantConfig,
        filesystem=filesystem or create_dummy_filesystem(),
        mode=mode,
        timeout=timeout,
        connect_host=connect_host,
        launcher_kind=launcher_kind,
        launcher_output_mode=launcher_output_mode,
        launcher_output_path=launcher_output_path,
        launcher_wrapper=launcher_wrapper,
    )


def create_dummy_transport_config(
    kind: str = "dummy_transport",
    host: str = "127.0.0.1",
    port: int = 9000,
    options: doubles.DummyTransportConfig | None = None,
    *,
    timeout: float | None = None,
    connect_host: str | None = None,
) -> contract.TransportConfig[doubles.DummyTransportConfig]:
    """Create a TransportConfig instance for testing."""

    return contract.TransportConfig(
        kind=kind,
        host=host,
        port=port,
        options=options if options is not None else doubles.DummyTransportConfig(),
        options_type=doubles.DummyTransportConfig,
        timeout=timeout,
        connect_host=connect_host,
    )


def create_dummy_session_config(
    implant_kind: str = "dummy",
    transport_kind: str = "dummy_transport",
    host: str = "127.0.0.1",
    port: int = 9000,
    *,
    implant: contract.ImplantConfig[contract.ParsedArguments] | None = None,
    transport: contract.TransportConfig[contract.ParsedArguments] | None = None,
    filesystem: contract.ImplantFilesystem | None = None,
    mode: config.ExecutionMode = config.DEFAULT_EXECUTION_MODE,
    timeout: float | None = None,
    connect_host: str | None = None,
    launcher_kind: config.LauncherKind = config.DEFAULT_LAUNCHER_KIND,
    launcher_output_mode: config.LauncherOutputMode = config.DEFAULT_LAUNCHER_OUTPUT_MODE,
    launcher_output_path: Path | None = None,
    launcher_wrapper: str | None = None,
) -> contract.SessionConfig:
    """Create a composed SessionConfig pairing implant and transport test configs."""

    implant_cfg = (
        implant
        if implant is not None
        else create_dummy_implant_config(
            kind=implant_kind,
            host=host,
            port=port,
            filesystem=filesystem,
            mode=mode,
            timeout=timeout,
            connect_host=connect_host,
            launcher_kind=launcher_kind,
            launcher_output_mode=launcher_output_mode,
            launcher_output_path=launcher_output_path,
            launcher_wrapper=launcher_wrapper,
        )
    )
    transport_cfg = (
        transport
        if transport is not None
        else create_dummy_transport_config(
            kind=transport_kind,
            host=host,
            port=port,
            timeout=timeout,
            connect_host=connect_host,
        )
    )

    return contract.SessionConfig(implant=implant_cfg, transport=transport_cfg)


@overload
def create_dummy_controller_request(
    text: str = "",
    argument_type: None = None,
) -> contract.IControllerRequest[contract.ControllerArguments]: ...


@overload
def create_dummy_controller_request[T: contract.ControllerArguments](
    text: str = "",
    argument_type: type[T] = ...,
) -> contract.IControllerRequest[T]: ...


def create_dummy_controller_request[T: contract.ControllerArguments](
    text: str = "",
    argument_type: type[T] | None = None,
) -> contract.IControllerRequest[T] | contract.IControllerRequest[contract.ControllerArguments]:
    """Create a ControllerRequest instance wrapping command text."""

    if argument_type is not None:
        return presentation.ControllerRequest[T](text)

    return presentation.ControllerRequest[contract.ControllerArguments](text)
