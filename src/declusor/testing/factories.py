"""Test double factory helpers and default test configuration builders."""

from pathlib import Path
from typing import overload

from declusor import config, contract
from declusor.testing import doubles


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


def create_dummy_implant_config(
    kind: str = "dummy",
    host: str = "127.0.0.1",
    port: int = 9000,
    filesystem: contract.ImplantFilesystem | None = None,
    options: doubles.DummyImplantConfig | None = None,
    mode: config.ExecutionMode = config.DEFAULT_EXECUTION_MODE,
    *,
    timeout: float | None = None,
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
) -> contract.TransportConfig[doubles.DummyTransportConfig]:
    """Create a TransportConfig instance for testing."""

    return contract.TransportConfig(
        kind=kind,
        host=host,
        port=port,
        options=options if options is not None else doubles.DummyTransportConfig(),
        options_type=doubles.DummyTransportConfig,
        timeout=timeout,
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

    from declusor.presentation.request import ControllerRequest

    if argument_type is not None:
        return ControllerRequest[T](text)

    return ControllerRequest[contract.ControllerArguments](text)
