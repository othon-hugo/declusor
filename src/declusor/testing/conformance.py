"""Reusable conformance test suites verifying implant and transport contract implementations."""

import ast
import dataclasses
import inspect
import shlex
import socket
import threading
from abc import ABC, abstractmethod
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Protocol, cast, overload

import pytest

from declusor import command, config, contract, controller, util
from declusor.testing import doubles


def assert_conforms_to_implant[T: contract.ParsedArguments](
    implant_cls: type[contract.IImplantExtension[T]],
    *,
    sample_options: Mapping[str, object] | None = None,
    tmp_path: Path | None = None,
) -> None:
    """Verify that a class satisfies the structural and behavioral invariants of IImplantExtension.

    Args:
        implant_cls: The implant class to test.
        sample_options: Optional custom CLI option mapping.
        tmp_path: Optional temporary directory for asset file validation.
    """

    assert inspect.isclass(implant_cls), f"{implant_cls!r} must be a class."
    assert issubclass(implant_cls, contract.IImplantExtension), f"{implant_cls!r} must subclass contract.IImplantExtension."

    _assert_implant_metadata_and_routes(implant_cls)

    parser = util.Parser(prog="test")
    implant_cls.configure_parser(parser)

    runtime = _assert_implant_config_and_runtime(implant_cls, sample_options=sample_options, tmp_path=tmp_path)
    _assert_implant_connection_lifecycle(runtime)


def _assert_implant_metadata_and_routes[T: contract.ParsedArguments](
    implant_cls: type[contract.IImplantExtension[T]],
) -> None:
    """Verify implant metadata attributes, capabilities, and normalized routes."""

    assert isinstance(implant_cls.name, str) and implant_cls.name.strip(), "implant.name must be a non-empty string."
    assert isinstance(implant_cls.description, str), "implant.description must be a string."
    assert isinstance(implant_cls.version, str), "implant.version must be a string."
    assert isinstance(implant_cls.target_runtime, str) and implant_cls.target_runtime.strip(), "implant.target_runtime must be a non-empty string."
    assert implant_cls.options_type is not None, "implant.options_type must be defined."
    assert isinstance(implant_cls.routes, Mapping), "implant.routes must be a mapping."
    assert isinstance(implant_cls.supported_launcher_kinds, frozenset), "implant.supported_launcher_kinds must be a frozenset."
    assert len(implant_cls.supported_launcher_kinds) > 0, "implant.supported_launcher_kinds cannot be empty."

    for kind in implant_cls.supported_launcher_kinds:
        assert isinstance(kind, config.LauncherKind), f"Invalid launcher kind in supported_launcher_kinds: {kind!r}."

    if implant_cls.supported_transports is not None:
        assert isinstance(implant_cls.supported_transports, frozenset), "implant.supported_transports must be None or a frozenset."
        for transport_name in implant_cls.supported_transports:
            assert isinstance(transport_name, str) and transport_name.strip(), f"Invalid transport name in supported_transports: {transport_name!r}."

    normalized_routes: set[str] = set()

    for route, registration in implant_cls.routes.items():
        assert isinstance(route, str) and route.strip(), "implant.routes must use non-empty string names."

        normalized_route = route.strip()

        assert normalized_route not in config.PROTECTED_ROUTES, f"implant.routes cannot override protected route {normalized_route!r}."
        assert normalized_route not in normalized_routes, f"implant.routes contains duplicate normalized route {normalized_route!r}."
        assert isinstance(registration, contract.RouteRegistration), f"implant.routes[{normalized_route!r}] must be RouteRegistration."

        normalized_routes.add(normalized_route)


def _assert_implant_config_and_runtime[T: contract.ParsedArguments](
    implant_cls: type[contract.IImplantExtension[T]],
    *,
    sample_options: Mapping[str, object] | None,
    tmp_path: Path | None,
) -> contract.IImplantRuntime:
    """Verify implant config construction, validation, launcher delivery, and runtime creation."""

    options = implant_cls.extract_options(sample_options or {})

    if tmp_path is not None:
        filesystem = contract.ImplantFilesystem.from_root(tmp_path)
        filesystem.launchers.mkdir(parents=True, exist_ok=True)
        filesystem.libraries.mkdir(parents=True, exist_ok=True)
        filesystem.modules.mkdir(parents=True, exist_ok=True)

        for ext in (".py", ".sh", ".bash", ".ps1", ".bat", ""):
            (filesystem.launchers / f"{implant_cls.name}_client{ext}").write_text("# client")
            (filesystem.launchers / f"{implant_cls.name}_stager{ext}").write_text("# stager")
            (filesystem.launchers / f"{implant_cls.name}{ext}").write_text("# client")

        implant_config = implant_cls.build_config("127.0.0.1", 9000, options, filesystem=filesystem)
    else:
        implant_config = implant_cls.build_config("127.0.0.1", 9000, options)

    assert isinstance(implant_config, contract.ImplantConfig), f"build_config must return ImplantConfig, got {type(implant_config)}."
    assert implant_config.kind == implant_cls.name, f"implant_config.kind ({implant_config.kind}) must match implant.name ({implant_cls.name})."
    assert implant_config.host == "127.0.0.1"
    assert implant_config.port == 9000
    assert implant_config.options_type == implant_cls.options_type

    implant_cls.validate(implant_config)

    for kind in implant_cls.supported_launcher_kinds:
        kind_config = dataclasses.replace(implant_config, launcher_kind=kind)
        implant_cls.validate(kind_config)
        kind_runtime = implant_cls.build_runtime(kind_config)

        assert isinstance(kind_runtime, contract.IImplantRuntime), f"build_runtime must return IImplantRuntime, got {type(kind_runtime)}."
        assert isinstance(kind_runtime.launcher, contract.LauncherDelivery), "runtime.launcher must return a LauncherDelivery instance."
        assert kind_runtime.launcher.kind == kind, f"runtime.launcher.kind ({kind_runtime.launcher.kind}) must match requested kind ({kind})."
        assert shlex.split(kind_runtime.launcher.wrapped_text), "runtime.launcher.wrapped_text must be shell-tokenizable."

    runtime = implant_cls.build_runtime(implant_config)

    assert isinstance(runtime, contract.IImplantRuntime), f"build_runtime must return IImplantRuntime, got {type(runtime)}."
    assert isinstance(runtime.launcher, contract.LauncherDelivery), "runtime.launcher must return a LauncherDelivery instance."
    assert isinstance(runtime.processor, contract.IImplantProcessor), "runtime.processor must implement IImplantProcessor."

    all_libraries = runtime.processor.load_all_libraries()
    assert isinstance(all_libraries, Mapping), "runtime.processor.load_all_libraries() must return a Mapping."

    return runtime


def _assert_implant_connection_lifecycle(runtime: contract.IImplantRuntime) -> None:
    """Verify connection instantiation, state guards, and idempotent closure."""

    dummy_transport = doubles.DummyTransport()
    connection = runtime.create_connection(dummy_transport)

    assert isinstance(connection, contract.IConnection), f"create_connection must return IConnection, got {type(connection)}."

    initial_state = connection.state
    assert initial_state in (contract.ConnectionState.CREATED, contract.ConnectionState.CONNECTED), (
        f"Initial state must be CREATED or CONNECTED, got {initial_state}."
    )

    if connection.state == contract.ConnectionState.CREATED:
        with pytest.raises(config.ConnectionError):
            connection.write(b"conformance_probe")
        with pytest.raises(config.ConnectionError):
            list(connection.read())
    else:
        connection.write(b"conformance_probe")
        assert len(dummy_transport.written_bytes) > 0, "Transport must record bytes after connection.write()."

    connection.close()

    assert connection.state == contract.ConnectionState.CLOSED, f"Connection state after close() must be CLOSED, got {connection.state}."
    assert dummy_transport.is_closed, "Transport must be closed after connection.close()."

    connection.close()

    with pytest.raises(config.ConnectionClosed):
        connection.write(b"probe_after_close")

    with pytest.raises(config.ConnectionError):
        connection.handshake()


def assert_conforms_to_transport[T: contract.ParsedArguments](
    transport_cls: type[contract.ITransportExtension[T]],
    *,
    sample_options: Mapping[str, object] | None = None,
) -> None:
    """Verify that a class satisfies the structural and behavioral invariants of ITransportExtension.

    Args:
        transport_cls: The transport extension class to test.
        sample_options: Optional custom CLI option mapping.
    """

    assert inspect.isclass(transport_cls), f"{transport_cls!r} must be a class."
    assert issubclass(transport_cls, contract.ITransportExtension), f"{transport_cls!r} must subclass contract.ITransportExtension."

    _assert_transport_metadata(transport_cls)

    parser = util.Parser(prog="test")
    transport_cls.configure_parser(parser)

    options = transport_cls.extract_options(sample_options or {})
    transport_config = transport_cls.build_config("127.0.0.1", 0, options)

    assert isinstance(transport_config, contract.TransportConfig), f"build_config must return TransportConfig, got {type(transport_config)}."
    assert transport_config.kind == transport_cls.name
    assert transport_config.host == "127.0.0.1"
    assert transport_config.port == 0
    assert transport_config.options_type == transport_cls.options_type

    transport_cls.validate(transport_config)

    runtime = transport_cls.build_runtime(transport_config)
    _assert_transport_runtime_and_connectors(transport_cls, runtime)


def _assert_transport_metadata[T: contract.ParsedArguments](
    transport_cls: type[contract.ITransportExtension[T]],
) -> None:
    """Verify transport extension metadata and capability descriptors."""

    assert isinstance(transport_cls.name, str) and transport_cls.name.strip(), "transport.name must be a non-empty string."
    assert isinstance(transport_cls.description, str), "transport.description must be a string."
    assert isinstance(transport_cls.version, str), "transport.version must be a string."
    assert transport_cls.options_type is not None, "transport.options_type must be defined."
    assert isinstance(transport_cls.supported_target_runtimes, frozenset), "transport.supported_target_runtimes must be a frozenset."
    assert len(transport_cls.supported_target_runtimes) > 0, "transport.supported_target_runtimes cannot be empty."

    for target_runtime in transport_cls.supported_target_runtimes:
        assert isinstance(target_runtime, str) and target_runtime.strip(), f"Invalid target runtime in supported_target_runtimes: {target_runtime!r}."

    capabilities = transport_cls.capabilities()
    assert isinstance(capabilities, contract.TransportCapabilities)
    assert capabilities.supported_runtimes == transport_cls.supported_target_runtimes


def _assert_transport_runtime_and_connectors[T: contract.ParsedArguments](
    transport_cls: type[contract.ITransportExtension[T]],
    runtime: contract.ITransportRuntime,
) -> None:
    """Verify transport runtime listener, wrapping, and connector rendering invariants."""

    assert isinstance(runtime, contract.ITransportRuntime), f"build_runtime must return ITransportRuntime, got {type(runtime)}."

    listener = runtime.create_listener()
    try:
        assert isinstance(listener, contract.ITransportListener), f"create_listener must return ITransportListener, got {type(listener)}."
        assert isinstance(listener.local_endpoint, str) and listener.local_endpoint.strip()
    finally:
        listener.close()
        listener.close()

    dummy_base = doubles.DummyTransport()
    wrapped = runtime.wrap_transport(dummy_base)
    try:
        assert isinstance(wrapped, contract.ITransport), f"wrap_transport must return ITransport, got {type(wrapped)}."
    finally:
        wrapped.close()
        assert wrapped.is_closed
        wrapped.close()

    with pytest.raises(TypeError):
        runtime.wrap_transport(None)  # type: ignore[arg-type]

    for target_runtime in transport_cls.supported_target_runtimes:
        connector = runtime.render_client_connector(target_runtime)
        assert isinstance(connector, str) and connector.strip(), f"render_client_connector({target_runtime!r}) must return a non-empty string."
        if target_runtime == config.TargetRuntime.PYTHON.value:
            ast.parse(connector, filename=f"<{transport_cls.name}-python-connector>", feature_version=(3, 6))
            assert "def _connect" in connector, "Python transport connector must define '_connect()'."

    with pytest.raises(config.TransportError):
        runtime.render_client_connector("__unsupported_target_runtime__")


def assert_python_connector_roundtrip[T: contract.ParsedArguments](
    transport_cls: type[contract.ITransportExtension[T]],
    *,
    options: Mapping[str, object] | None = None,
    payloads: Sequence[tuple[bytes, bytes]] = ((b"ping", b"pong"), (b"\x00\xffbinary", b"ok\x01\xfe")),
    test_socket_upgrade: bool = True,
) -> None:
    """Exercise a transport's rendered Python connector over loopback TCP.

    Verifies both STAGELESS ``_connect()`` (fresh socket creation) and, when
    ``test_socket_upgrade=True`` and supported by the transport, STAGED
    ``_connect(sock)`` (upgrading a pre-connected socket).
    """

    modes: list[bool] = [False]

    if test_socket_upgrade and transport_cls.supports_socket_upgrade:
        modes.append(True)

    for upgrade_mode in modes:
        _run_connector_roundtrip_mode(transport_cls, options=options, payloads=payloads, upgrade_mode=upgrade_mode)


class _ClientChannel(Protocol):
    """Minimal protocol for transport client channels executed by connector snippets."""

    def write(self, data: bytes) -> None: ...
    def read_exact(self, size: int) -> bytes | None: ...
    def close(self) -> None: ...


class _ConnectFn(Protocol):
    """Callable signature for transport Python connector ``_connect`` entry points."""

    @overload
    def __call__(self) -> _ClientChannel: ...
    @overload
    def __call__(self, sock: socket.socket) -> _ClientChannel: ...


def _run_connector_roundtrip_mode[T: contract.ParsedArguments](
    transport_cls: type[contract.ITransportExtension[T]],
    *,
    options: Mapping[str, object] | None,
    payloads: Sequence[tuple[bytes, bytes]],
    upgrade_mode: bool,
) -> None:
    """Execute one bidirectional loopback TCP round-trip for a transport Python connector."""

    parsed_opts = transport_cls.extract_options(options or {})
    probe_cfg = transport_cls.build_config("127.0.0.1", 0, parsed_opts)
    listener = transport_cls.build_runtime(probe_cfg).create_listener()
    client_errors: list[BaseException] = []

    try:
        port = int(listener.local_endpoint.rsplit(":", 1)[1])
        runtime_cfg = transport_cls.build_config("127.0.0.1", port, parsed_opts)
        runtime = transport_cls.build_runtime(runtime_cfg)
        connector_source = runtime.render_client_connector(config.TargetRuntime.PYTHON.value)
        namespace: dict[str, object] = {}
        exec(compile(connector_source, f"<{transport_cls.name}-connector>", "exec"), namespace)
        connect_fn = cast(_ConnectFn, namespace["_connect"])

        def _client() -> None:
            raw_sock: socket.socket | None = None
            chan: _ClientChannel | None = None
            try:
                if upgrade_mode:
                    raw_sock = socket.create_connection(("127.0.0.1", port), timeout=5.0)
                    chan = connect_fn(raw_sock)
                else:
                    chan = connect_fn()

                for outbound, expected_reply in payloads:
                    chan.write(outbound)
                    received = chan.read_exact(len(expected_reply))
                    assert received == expected_reply
            except BaseException as exc:
                client_errors.append(exc)
            finally:
                if chan is not None:
                    chan.close()
                elif raw_sock is not None:
                    raw_sock.close()

        thread = threading.Thread(target=_client, daemon=True)
        thread.start()

        accepted = listener.accept(timeout=5.0)
        server_transport = runtime.wrap_transport(accepted)

        try:
            server_transport.establish()

            for expected_outbound, reply in payloads:
                received = server_transport.read_exact(len(expected_outbound))
                assert received == expected_outbound
                server_transport.write(reply)
        finally:
            server_transport.close()

        thread.join(timeout=5.0)
        assert not thread.is_alive(), f"Connector client thread hung (upgrade_mode={upgrade_mode})."
        assert not client_errors, f"Connector client failed (upgrade_mode={upgrade_mode}): {client_errors[0]}"
    finally:
        listener.close()


class ImplantConformanceTestSuite[T: contract.ParsedArguments]:
    """Base pytest test suite for verifying full contract conformance of a client implant."""

    @pytest.fixture
    def implant_class(self) -> type[contract.IImplantExtension[T]]:
        """Subclasses must override this to provide the implant class under test."""

        raise NotImplementedError

    @pytest.fixture
    def sample_options(self) -> Mapping[str, object]:
        """Optional custom option mapping for the implant."""

        return {}

    def test_implant_metadata(self, implant_class: type[contract.IImplantExtension[T]]) -> None:
        """Verify implant defines valid name, description, version, and target_runtime."""

        assert isinstance(implant_class.name, str) and implant_class.name.strip()
        assert isinstance(implant_class.description, str)
        assert isinstance(implant_class.version, str)
        assert isinstance(implant_class.target_runtime, str) and implant_class.target_runtime.strip()
        assert implant_class.options_type is not None
        assert isinstance(implant_class.routes, Mapping)
        assert isinstance(implant_class.supported_launcher_kinds, frozenset)
        assert len(implant_class.supported_launcher_kinds) > 0

    def test_configure_parser_callable(self, implant_class: type[contract.IImplantExtension[T]]) -> None:
        """Verify configure_parser accepts a Parser without error."""

        parser = util.Parser(prog="conformance")
        implant_class.configure_parser(parser)

    def test_build_config_contract(
        self,
        implant_class: type[contract.IImplantExtension[T]],
        sample_options: Mapping[str, object],
        tmp_path: Path,
    ) -> None:
        """Verify build_config returns an immutable ImplantConfig instance matching the implant."""

        filesystem = contract.ImplantFilesystem.from_root(tmp_path)
        options = implant_class.extract_options(sample_options)
        implant_config = implant_class.build_config("10.0.0.1", 4444, options, filesystem=filesystem)

        assert isinstance(implant_config, contract.ImplantConfig)
        assert implant_config.kind == implant_class.name
        assert implant_config.host == "10.0.0.1"
        assert implant_config.port == 4444

    def test_full_conformance(
        self,
        implant_class: type[contract.IImplantExtension[T]],
        sample_options: Mapping[str, object],
        tmp_path: Path,
    ) -> None:
        """Run full implant contract invariant suite."""

        assert_conforms_to_implant(
            implant_class,
            sample_options=sample_options,
            tmp_path=tmp_path,
        )


class TransportConformanceTestSuite[T: contract.ParsedArguments]:
    """Base pytest test suite for verifying full contract conformance of a wire transport."""

    @pytest.fixture
    def transport_class(self) -> type[contract.ITransportExtension[T]]:
        """Subclasses must override this to provide the transport extension class under test."""

        raise NotImplementedError

    @pytest.fixture
    def sample_options(self) -> Mapping[str, object]:
        """Optional custom option mapping for the transport."""

        return {}

    def test_transport_metadata(self, transport_class: type[contract.ITransportExtension[T]]) -> None:
        """Verify transport defines valid name, description, version, and supported_target_runtimes."""

        assert isinstance(transport_class.name, str) and transport_class.name.strip()
        assert isinstance(transport_class.description, str)
        assert isinstance(transport_class.version, str)
        assert transport_class.options_type is not None
        assert isinstance(transport_class.supported_target_runtimes, frozenset)
        assert len(transport_class.supported_target_runtimes) > 0

    def test_configure_parser_callable(self, transport_class: type[contract.ITransportExtension[T]]) -> None:
        """Verify configure_parser accepts a Parser without error."""

        parser = util.Parser(prog="conformance")
        transport_class.configure_parser(parser)

    def test_build_config_contract(
        self,
        transport_class: type[contract.ITransportExtension[T]],
        sample_options: Mapping[str, object],
    ) -> None:
        """Verify build_config returns an immutable TransportConfig matching the transport."""

        options = transport_class.extract_options(sample_options)
        transport_config = transport_class.build_config("127.0.0.1", 0, options)

        assert isinstance(transport_config, contract.TransportConfig)
        assert transport_config.kind == transport_class.name
        assert transport_config.host == "127.0.0.1"
        assert transport_config.port == 0

    def test_full_conformance(
        self,
        transport_class: type[contract.ITransportExtension[T]],
        sample_options: Mapping[str, object],
    ) -> None:
        """Run full transport contract invariant suite."""

        assert_conforms_to_transport(
            transport_class,
            sample_options=sample_options,
        )


class InteractiveShellTestSuite[TConnection: contract.IConnection, TProcessor: contract.IImplantProcessor](ABC):
    """Base conformance test suite verifying interactive remote shell support in client implants."""

    @pytest.fixture
    @abstractmethod
    def implant_class(self) -> contract.ImplantExtensionType:
        """Subclasses must provide the client implant extension class under test."""

        raise NotImplementedError

    @property
    def forbidden_delimiters(self) -> Sequence[bytes]:
        """Delimiters or control tokens that must never leak into raw view output."""

        return ()

    @abstractmethod
    def create_connected_session(
        self,
        tmp_path: Path,
        transport: contract.ITransport,
        timeout: float,
    ) -> tuple[TConnection, TProcessor]:
        """Establish and return a connected connection and implant processor over the given transport."""

        raise NotImplementedError

    @abstractmethod
    def run_mock_client_responder(
        self,
        client_transport: contract.ITransport,
        responses: Mapping[str, bytes],
        stop_event: threading.Event,
    ) -> None:
        """Run simulated client responder servicing commands until stop_event is signaled."""

        raise NotImplementedError

    @abstractmethod
    def run_mock_client_abrupt_disconnect(
        self,
        client_transport: contract.ITransport,
    ) -> None:
        """Simulate client-side abrupt network disconnect during an active shell session."""

        raise NotImplementedError

    def is_connection_idle(self, connection: TConnection) -> bool:
        """Check if connection is in an idle state ready for the next command."""

        return True

    def test_implant_declares_canonical_shell_route(
        self,
        implant_class: contract.ImplantExtensionType,
    ) -> None:
        """Verify implant declares a 'shell' route wired to controller.call_shell."""

        assert "shell" in implant_class.routes, f"Implant {implant_class.name} must declare a 'shell' route."

        registration = implant_class.routes["shell"]

        assert registration.controller is controller.call_shell, (
            f"Implant {implant_class.name} 'shell' route controller must be controller.call_shell, got {registration.controller}."
        )

    def test_launch_shell__multiple_interactive_commands__streams_outputs_without_delimiter_leak(
        self,
        tmp_path: Path,
    ) -> None:
        """Verify interactive shell executes multiple commands, streams output, and prevents delimiter leaks."""

        client_transport, server_transport = doubles.create_memory_transport_pair()
        initial_timeout = 2.0
        connection, processor = self.create_connected_session(tmp_path, server_transport, initial_timeout)

        responses: Mapping[str, bytes] = {
            "echo alpha": b"alpha_output_ok\n",
            "echo beta": b"beta_output_ok\n",
        }
        interactions = (
            ("echo alpha", b"alpha_output_ok"),
            ("echo beta", b"beta_output_ok"),
        )

        view = doubles.DummyView()
        input_source = doubles.PacedInteractiveInputSource(
            interactions,
            view,
            is_idle_predicate=lambda: self.is_connection_idle(connection),
            timeout=3.0,
        )
        session = contract.SessionContext(
            connection=connection,
            view=view,
            implant_processor=processor,
            input_source=input_source,
        )

        banner = "=== Interactive Remote Shell ==="
        cmd = command.LaunchShell(command.LaunchShellDTO(banner=banner))

        stop_responder = threading.Event()
        responder_thread = threading.Thread(
            target=self.run_mock_client_responder,
            args=(client_transport, responses, stop_responder),
            daemon=True,
        )
        responder_thread.start()

        try:
            session.execute(cmd)

            assert any(banner in msg for msg in view.messages), f"Banner {banner!r} missing from view messages."

            accumulated_output = b"".join(view.binary_data)

            assert b"alpha_output_ok" in accumulated_output, "Output from first interactive command was not received."
            assert b"beta_output_ok" in accumulated_output, "Output from second interactive command was not received."

            for delimiter in self.forbidden_delimiters:
                assert delimiter not in accumulated_output, f"Forbidden delimiter {delimiter!r} leaked into view."

            assert not view.errors, f"Unexpected view errors occurred: {view.errors}"
            assert not cmd.errors, f"Unexpected task pool errors: {cmd.errors}"

            stop_responder.set()
            responder_thread.join(timeout=2.0)
            assert not responder_thread.is_alive(), "Responder thread failed to terminate."

            assert not cmd.is_running, "Interactive shell background tasks remained alive."

            if not connection.is_closed:
                assert connection.timeout == initial_timeout, (
                    f"Connection timeout was not restored (expected {initial_timeout}, got {connection.timeout})."
                )
        finally:
            stop_responder.set()
            responder_thread.join(timeout=1.0)
            client_transport.close()
            server_transport.close()
            connection.close()

    def test_launch_shell__immediate_keyboard_interrupt_before_input__exits_cleanly_without_error(
        self,
        tmp_path: Path,
    ) -> None:
        """Verify immediate KeyboardInterrupt exits cleanly without modifying connection state."""

        client_transport, server_transport = doubles.create_memory_transport_pair()
        initial_timeout = 2.0
        connection, processor = self.create_connected_session(tmp_path, server_transport, initial_timeout)

        view = doubles.DummyView()
        input_source = doubles.DisconnectAwareInputSource(input_exception=KeyboardInterrupt())
        session = contract.SessionContext(
            connection=connection,
            view=view,
            implant_processor=processor,
            input_source=input_source,
        )

        cmd = command.LaunchShell(command.LaunchShellDTO())

        try:
            session.execute(cmd)

            assert not view.errors, f"Unexpected view errors occurred: {view.errors}"
            assert not cmd.errors, f"Unexpected task pool errors: {cmd.errors}"
            assert connection.state == contract.ConnectionState.CONNECTED, f"Connection state changed unexpectedly: {connection.state}"
            assert connection.timeout == initial_timeout, (
                f"Connection timeout was not restored (expected {initial_timeout}, got {connection.timeout})."
            )
            assert not cmd.is_running, "Interactive shell background tasks remained alive."
        finally:
            client_transport.close()
            server_transport.close()
            connection.close()

    def test_launch_shell__client_disconnects_during_command__terminates_gracefully(
        self,
        tmp_path: Path,
    ) -> None:
        """Verify shell terminates cleanly when remote client abruptly disconnects during command execution."""

        client_transport, server_transport = doubles.create_memory_transport_pair()
        initial_timeout = 2.0
        connection, processor = self.create_connected_session(tmp_path, server_transport, initial_timeout)

        view = doubles.DummyView()
        cmd = command.LaunchShell(command.LaunchShellDTO())
        input_source = doubles.DisconnectAwareInputSource(
            inputs=["long_running_task\n"],
            stop_event=cmd.stop_event,
            timeout=3.0,
        )
        session = contract.SessionContext(
            connection=connection,
            view=view,
            implant_processor=processor,
            input_source=input_source,
        )

        disconnect_thread = threading.Thread(
            target=self.run_mock_client_abrupt_disconnect,
            args=(client_transport,),
            daemon=True,
        )
        disconnect_thread.start()

        try:
            session.execute(cmd)

            assert not view.errors, f"Unexpected view errors occurred: {view.errors}"
            assert not cmd.errors, f"Unexpected task pool errors: {cmd.errors}"
            assert cmd.stop_event.is_set(), "Stop event was not set upon remote client disconnect."

            disconnect_thread.join(timeout=2.0)
            assert not disconnect_thread.is_alive(), "Disconnect thread failed to terminate."

            assert not cmd.is_running, "Interactive shell background tasks remained alive."

            if not connection.is_closed:
                assert connection.timeout == initial_timeout, (
                    f"Connection timeout was not restored (expected {initial_timeout}, got {connection.timeout})."
                )
        finally:
            disconnect_thread.join(timeout=1.0)
            client_transport.close()
            server_transport.close()
            connection.close()
