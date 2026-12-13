"""Test double factory helpers and default test configuration builders."""

from pathlib import Path
from typing import overload

from declusor import config, contract
from declusor.testing import doubles


def create_test_session(
    connection: contract.IConnection | None = None,
    view: contract.IView | None = None,
    input_source: contract.IInputSource | None = None,
    files: contract.IPluginProcessor | None = None,
) -> contract.SessionContext:
    """Create a SessionContext populated with test doubles by default.

    Args:
        connection: Connection double to inject. Defaults to doubles.DummyConnection.
        view: View double to inject. Defaults to doubles.DummyView.
        input_source: Input source double to inject. Defaults to doubles.DummyInputSource.
        files: File store double to inject. Defaults to doubles.DummyPluginFileStore.

    Returns:
        A ready-to-use SessionContext instance.
    """

    return contract.SessionContext(
        connection=connection or doubles.DummyConnection(),
        view=view or doubles.DummyView(),
        input_source=input_source or doubles.DummyInputSource(),
        plugin_processor=files or doubles.DummyPluginFileStore(),
    )


def create_dummy_filesystem(root: Path = Path(".")) -> contract.PluginFilesystem:
    """Create a PluginFilesystem pointing all directories at ``root``."""

    return contract.PluginFilesystem(
        root=root,
        assets=root,
        launchers=root,
        modules=root,
        libraries=root,
    )


def create_dummy_plugin_config(
    kind: str = "dummy",
    host: str = "127.0.0.1",
    port: int = 9000,
    filesystem: contract.PluginFilesystem | None = None,
    options: doubles.DummyConfig | None = None,
    mode: config.ExecutionMode = config.DEFAULT_EXECUTION_MODE,
    *,
    timeout: float | None = None,
    launcher_kind: config.LauncherKind = config.DEFAULT_LAUNCHER_KIND,
    launcher_output_mode: config.LauncherOutputMode = config.DEFAULT_LAUNCHER_OUTPUT_MODE,
    launcher_output_path: Path | None = None,
    launcher_wrapper: str | None = None,
    transport_layer: config.TransportLayer = config.DEFAULT_TRANSPORT_LAYER,
    transport_key: bytes | None = None,
) -> contract.PluginConfig[doubles.DummyConfig]:
    """Create a PluginConfig instance for testing.

    Args:
        kind: Client implementation identifier. Defaults to "dummy".
        host: Host address. Defaults to "127.0.0.1".
        port: Port number. Defaults to 9000.
        filesystem: Optional PluginFilesystem instance. Defaults to None.
        options: Plugin options dictionary. Defaults to empty doubles.DummyConfig.
        mode: Application execution mode.
        timeout: Default network socket operation timeout in seconds.
        launcher_kind: Client launcher delivery style.
        launcher_output_mode: Delivery mode for the generated client launcher.
        launcher_output_path: Destination file path when launcher_output_mode is FILE.
        launcher_wrapper: Optional shell invocation wrapper template.
        transport_layer: Selected transport layer protocol.
        transport_key: Optional pre-shared key bytes for the transport layer.

    Returns:
        An immutable PluginConfig dataclass instance.
    """

    return contract.PluginConfig(
        kind=kind,
        host=host,
        port=port,
        options=options if options is not None else doubles.DummyConfig(),
        options_type=doubles.DummyConfig,
        filesystem=filesystem or create_dummy_filesystem(),
        mode=mode,
        timeout=timeout,
        launcher_kind=launcher_kind,
        launcher_output_mode=launcher_output_mode,
        launcher_output_path=launcher_output_path,
        launcher_wrapper=launcher_wrapper,
        transport_layer=transport_layer,
        transport_key=transport_key,
    )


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
    """Create a ControllerRequest instance wrapping command text.

    Args:
        text: Raw command string passed to the controller.
        argument_type: Optional expected ControllerArguments TypedDict type.

    Returns:
        An IControllerRequest instance.
    """

    from declusor.presentation.request import ControllerRequest

    if argument_type is not None:
        return ControllerRequest[T](text)

    return ControllerRequest[contract.ControllerArguments](text)
