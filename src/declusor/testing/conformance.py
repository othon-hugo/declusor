"""Reusable conformance test suites verifying implant and transport contract implementations."""

import ast
import dataclasses
import inspect
import os
import shlex
import shutil
import socket
import subprocess
import threading
import time
from abc import ABC, abstractmethod
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Final, Protocol, cast, overload

import pytest

from declusor import command, config, contract, controller, core, util
from declusor.testing import doubles

__all__ = [
    "ImplantConformanceTestSuite",
    "InteractiveShellTestSuite",
    "TransportConformanceTestSuite",
    "assert_bash_connector_roundtrip",
    "assert_conforms_to_implant",
    "assert_conforms_to_transport",
    "assert_python_connector_roundtrip",
]

_CONNECTOR_MARKER: Final[str] = "DECLUSOR_CONFORMANCE_CONNECTOR"
_PRE_UPGRADE_SENTINEL: Final[bytes] = b"STAGE1_PROBE\n"
_BASH_CLIENT_PING: Final[bytes] = b"declusor_bash_ping"
_BASH_SERVER_PONG: Final[bytes] = b"declusor_bash_pong"
_ACCEPT_POLL_SLICE_SECONDS: Final[float] = 0.1
_ROUNDTRIP_TIMEOUT_SECONDS: Final[float] = 5.0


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
    _assert_implant_parser_compatibility(implant_cls)

    runtime = _assert_implant_config_and_runtime(implant_cls, sample_options=sample_options, tmp_path=tmp_path)
    _assert_implant_connection_lifecycle(runtime)


def _marker_connector_for_runtime(target_runtime: str) -> str:
    """Return a sanitization-safe connector snippet carrying ``_CONNECTOR_MARKER``."""

    if target_runtime == config.TargetRuntime.PYTHON.value:
        return f'def _connect(sock=None):\n    _marker = "{_CONNECTOR_MARKER}"\n    return sock'

    if target_runtime == config.TargetRuntime.BASH.value:
        return f': "{_CONNECTOR_MARKER}"\nexec 3<>"/dev/tcp/127.0.0.1/9000" || exit 1'

    return f': "{_CONNECTOR_MARKER}"'


def _decode_launcher_payload(delivery_text: str) -> str:
    """Decode hex-encoded launcher payloads when valid hex, otherwise return raw text."""

    try:
        return bytes.fromhex(delivery_text).decode("utf-8", errors="replace")
    except ValueError:
        return delivery_text


def _assert_implant_parser_compatibility[T: contract.ParsedArguments](
    implant_cls: type[contract.IImplantExtension[T]],
) -> None:
    """Verify implant CLI options do not collide with core DeclusorParser flags."""

    transport_name = sorted(implant_cls.supported_transports)[0] if implant_cls.supported_transports else "conformance_transport"

    class _CompatTransport(doubles.DummyTransportExtension):
        name = transport_name
        supported_runtimes = frozenset({implant_cls.target_runtime})
        binary_safe = True
        supports_socket_upgrade = True

    implant_manager = core.ImplantManager()
    implant_manager.register(implant_cls)
    transport_manager = core.TransportManager()
    transport_manager.register(_CompatTransport)

    parser = core.DeclusorParser("declusor")
    parser.parse(implant_manager, transport_manager, ["127.0.0.1", "9000", "-i", implant_cls.name, "-t", transport_name])

    wildcard_cfg = parser.parse(
        implant_manager,
        transport_manager,
        ["0.0.0.0", "9000", "--connect-host", "10.0.0.5", "-i", implant_cls.name, "-t", transport_name],
    )
    assert wildcard_cfg.implant.effective_connect_host == "10.0.0.5"
    assert wildcard_cfg.transport.effective_connect_host == "10.0.0.5"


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

    capabilities = implant_cls.capabilities()
    assert isinstance(capabilities, contract.ImplantCapabilities)
    assert capabilities.target_runtime == implant_cls.target_runtime
    assert capabilities.supported_launcher_kinds == implant_cls.supported_launcher_kinds
    assert capabilities.supported_transports == implant_cls.supported_transports
    assert capabilities.requires_binary_stream == implant_cls.requires_binary_stream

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
    assert implant_config.filesystem.assets.is_dir(), f"implant assets directory does not exist: {implant_config.filesystem.assets}"

    implant_cls.validate(implant_config)

    timed_config = dataclasses.replace(implant_config, timeout=4.25)
    timed_tx = doubles.DummyTransport()
    timed_conn = implant_cls.build_runtime(timed_config).create_connection(timed_tx)
    try:
        assert _get_transport_timeout(timed_tx) == 4.25, (
            f"Implant {implant_cls.name!r} must propagate ImplantConfig.timeout to created connection transport."
        )
    finally:
        timed_conn.close()

    marker_connector = _marker_connector_for_runtime(implant_cls.target_runtime)

    for kind in implant_cls.supported_launcher_kinds:
        kind_config = dataclasses.replace(implant_config, launcher_kind=kind)
        implant_cls.validate(kind_config)
        kind_runtime = implant_cls.build_runtime(kind_config, client_connector=marker_connector)

        assert isinstance(kind_runtime, contract.IImplantRuntime), f"build_runtime must return IImplantRuntime, got {type(kind_runtime)}."
        assert isinstance(kind_runtime.launcher, contract.LauncherDelivery), "runtime.launcher must return a LauncherDelivery instance."
        assert kind_runtime.launcher.kind == kind, f"runtime.launcher.kind ({kind_runtime.launcher.kind}) must match requested kind ({kind})."
        assert shlex.split(kind_runtime.launcher.wrapped_text), "runtime.launcher.wrapped_text must be shell-tokenizable."

        if kind is config.LauncherKind.STAGELESS:
            decoded_payload = _decode_launcher_payload(kind_runtime.launcher.text)
            assert _CONNECTOR_MARKER in decoded_payload, (
                f"Implant {implant_cls.name!r} STAGELESS launcher must embed client_connector ({_CONNECTOR_MARKER})."
            )
        elif kind is config.LauncherKind.STAGED:
            stage1_transport = doubles.DummyTransport()
            kind_runtime.bootstrap_stage1(stage1_transport)
            assert stage1_transport.written_bytes, f"Implant {implant_cls.name!r} STAGED bootstrap_stage1() wrote no bytes."
            assert _CONNECTOR_MARKER.encode("utf-8") in stage1_transport.written_bytes, (
                f"Implant {implant_cls.name!r} STAGED bootstrap_stage1() must embed client_connector ({_CONNECTOR_MARKER})."
            )

    runtime = implant_cls.build_runtime(implant_config)

    assert isinstance(runtime, contract.IImplantRuntime), f"build_runtime must return IImplantRuntime, got {type(runtime)}."
    assert isinstance(runtime.launcher, contract.LauncherDelivery), "runtime.launcher must return a LauncherDelivery instance."
    assert isinstance(runtime.processor, contract.IImplantProcessor), "runtime.processor must implement IImplantProcessor."

    all_libraries = runtime.processor.load_all_libraries()
    assert isinstance(all_libraries, Mapping), "runtime.processor.load_all_libraries() must return a Mapping."

    return runtime


def _get_transport_timeout(transport: contract.ITransport) -> float | None:
    """Read ``transport.timeout`` without triggering mypy narrowing across indirect mutations."""

    return transport.timeout


def _assert_implant_connection_lifecycle(runtime: contract.IImplantRuntime) -> None:
    """Verify connection instantiation, state guards, and idempotent closure."""

    dummy_transport = doubles.DummyTransport()
    connection = runtime.create_connection(dummy_transport)

    assert isinstance(connection, contract.IConnection), f"create_connection must return IConnection, got {type(connection)}."
    assert isinstance(connection.renderer, contract.IOperationRenderer), "connection.renderer must implement IOperationRenderer."
    rendered_cmd = connection.renderer.render_operation_command(config.OperationCode.EXEC_COMMAND, "echo ok")
    assert rendered_cmd is None or isinstance(rendered_cmd, str), "render_operation_command must return str or None."

    connection.timeout = 2.5
    assert _get_transport_timeout(dummy_transport) == 2.5, "connection.timeout setter must propagate value to underlying transport."
    connection.timeout = None
    assert _get_transport_timeout(dummy_transport) is None, "connection.timeout setter must propagate None to underlying transport."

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

    with pytest.raises(config.ConnectionClosed):
        list(connection.read())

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
    _assert_transport_parser_compatibility(transport_cls)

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

    timed_cfg = transport_cls.build_config("127.0.0.1", 0, options, timeout=4.25)
    timed_base = doubles.DummyTransport()
    timed_base.timeout = 1.0
    timed_wrapped = transport_cls.build_runtime(timed_cfg).wrap_transport(timed_base)
    try:
        assert _get_transport_timeout(timed_base) == 4.25, (
            f"Transport {transport_cls.name!r} must propagate TransportConfig.timeout in wrap_transport()."
        )
    finally:
        timed_wrapped.close()

    untimed_cfg = transport_cls.build_config("127.0.0.1", 0, options, timeout=None)
    preserved_base = doubles.DummyTransport()
    preserved_base.timeout = 1.75
    untimed_wrapped = transport_cls.build_runtime(untimed_cfg).wrap_transport(preserved_base)
    try:
        assert _get_transport_timeout(preserved_base) == 1.75, (
            f"Transport {transport_cls.name!r} must preserve existing transport timeout when TransportConfig.timeout is None."
        )
    finally:
        untimed_wrapped.close()


def _assert_transport_parser_compatibility[T: contract.ParsedArguments](
    transport_cls: type[contract.ITransportExtension[T]],
) -> None:
    """Verify transport CLI options do not collide with core DeclusorParser flags."""

    target_runtime_name = sorted(transport_cls.supported_runtimes)[0]

    class _CompatImplant(doubles.DummyImplant):
        name = "conformance_implant"
        target_runtime = target_runtime_name
        requires_binary_stream = transport_cls.binary_safe

    implant_manager = core.ImplantManager()
    implant_manager.register(_CompatImplant)
    transport_manager = core.TransportManager()
    transport_manager.register(transport_cls)

    parser = core.DeclusorParser("declusor")
    parser.parse(implant_manager, transport_manager, ["127.0.0.1", "9000", "-i", _CompatImplant.name, "-t", transport_cls.name])

    wildcard_cfg = parser.parse(
        implant_manager,
        transport_manager,
        ["0.0.0.0", "9000", "--connect-host", "10.0.0.5", "-i", _CompatImplant.name, "-t", transport_cls.name],
    )
    assert wildcard_cfg.implant.effective_connect_host == "10.0.0.5"
    assert wildcard_cfg.transport.effective_connect_host == "10.0.0.5"


def _assert_transport_metadata[T: contract.ParsedArguments](
    transport_cls: type[contract.ITransportExtension[T]],
) -> None:
    """Verify transport extension metadata and capability descriptors."""

    assert isinstance(transport_cls.name, str) and transport_cls.name.strip(), "transport.name must be a non-empty string."
    assert isinstance(transport_cls.description, str), "transport.description must be a string."
    assert isinstance(transport_cls.version, str), "transport.version must be a string."
    assert transport_cls.options_type is not None, "transport.options_type must be defined."
    assert isinstance(transport_cls.supported_runtimes, frozenset), "transport.supported_runtimes must be a frozenset."
    assert len(transport_cls.supported_runtimes) > 0, "transport.supported_runtimes cannot be empty."

    for target_runtime in transport_cls.supported_runtimes:
        assert isinstance(target_runtime, str) and target_runtime.strip(), f"Invalid target runtime in supported_runtimes: {target_runtime!r}."

    capabilities = transport_cls.capabilities()
    assert isinstance(capabilities, contract.TransportCapabilities)
    assert capabilities.supported_runtimes == transport_cls.supported_runtimes
    assert capabilities.binary_safe == transport_cls.binary_safe
    assert capabilities.supports_socket_upgrade == transport_cls.supports_socket_upgrade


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
        assert isinstance(listener.local_port, int) and listener.local_port >= 0
    finally:
        listener.close()
        listener.close()

    dummy_base = doubles.DummyTransport()
    wrapped = runtime.wrap_transport(dummy_base)
    try:
        assert isinstance(wrapped, contract.ITransport), f"wrap_transport must return ITransport, got {type(wrapped)}."
        assert isinstance(wrapped.metadata, Mapping), "transport.metadata must be a Mapping."

        wrapped.timeout = 2.5
        assert _get_transport_timeout(dummy_base) == 2.5, "wrapped transport timeout setter must propagate to base transport."
        wrapped.timeout = None
        assert _get_transport_timeout(dummy_base) is None, "wrapped transport timeout setter must propagate None to base transport."
        with pytest.raises(ValueError):
            wrapped.timeout = -1.0
    finally:
        wrapped.close()
        assert wrapped.is_closed
        wrapped.close()

    with pytest.raises(config.ConnectionClosed):
        wrapped.read()

    with pytest.raises(config.ConnectionClosed):
        wrapped.write(b"x")

    with pytest.raises(TypeError):
        runtime.wrap_transport(None)  # type: ignore[arg-type]

    for target_runtime in transport_cls.supported_runtimes:
        connector = runtime.render_client_connector(target_runtime, host="10.0.0.2", port=4567)
        assert isinstance(connector, str) and connector.strip(), f"render_client_connector({target_runtime!r}) must return a non-empty string."
        assert "10.0.0.2" in connector, f"Connector for {target_runtime!r} must embed overridden host."
        assert "4567" in connector, f"Connector for {target_runtime!r} must embed overridden port."

        if target_runtime == config.TargetRuntime.PYTHON.value:
            _assert_python_connector_contract(transport_cls, connector)
        elif target_runtime == config.TargetRuntime.BASH.value:
            proc = subprocess.run(["bash", "-n"], input=connector, text=True, capture_output=True, check=False)
            assert proc.returncode == 0, f"Bash connector syntax error for {transport_cls.name!r}: {proc.stderr}"

    with pytest.raises(config.TransportError):
        runtime.render_client_connector("__unsupported_target_runtime__")


def _assert_python_connector_contract[T: contract.ParsedArguments](
    transport_cls: type[contract.ITransportExtension[T]],
    connector: str,
) -> None:
    """Validate Python 3.6+ syntax, callable ``_connect`` entry point, and upgrade signature."""

    ast.parse(connector, filename=f"<{transport_cls.name}-python-connector>", feature_version=(3, 6))
    namespace: dict[str, object] = {}
    exec(compile(connector, f"<{transport_cls.name}-python-connector>", "exec"), namespace)
    connect_obj = namespace.get("_connect")
    assert callable(connect_obj), "Python transport connector must define a callable '_connect'."

    sig = inspect.signature(connect_obj)
    required_params = [
        param
        for param in sig.parameters.values()
        if param.kind in (inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD) and param.default is inspect.Parameter.empty
    ]
    assert not required_params, "Python transport connector '_connect()' must be callable with zero required arguments."

    if transport_cls.supports_socket_upgrade:
        positional_params = [
            param
            for param in sig.parameters.values()
            if param.kind in (inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD, inspect.Parameter.VAR_POSITIONAL)
        ]
        assert positional_params, "Transport with supports_socket_upgrade=True must accept a positional argument in '_connect(sock=None)'."


def assert_python_connector_roundtrip[T: contract.ParsedArguments](
    transport_cls: type[contract.ITransportExtension[T]],
    *,
    options: Mapping[str, object] | None = None,
    payloads: Sequence[tuple[bytes, bytes]] = (
        (b"ping", b"pong"),
        (b"\x00\xffbinary", b"ok\x01\xfe"),
        (b"X" * 8192, b"Y" * 8192),
    ),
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
    accepted: contract.ITransport | None = None
    server_transport: contract.ITransport | None = None
    thread: threading.Thread | None = None

    try:
        port = listener.local_port
        runtime_cfg = transport_cls.build_config("127.0.0.1", port, parsed_opts)
        runtime = transport_cls.build_runtime(runtime_cfg)
        connector_source = runtime.render_client_connector(config.TargetRuntime.PYTHON.value, host="127.0.0.1", port=port)
        namespace: dict[str, object] = {}
        exec(compile(connector_source, f"<{transport_cls.name}-connector>", "exec"), namespace)
        connect_fn = cast(_ConnectFn, namespace["_connect"])

        def _recv_exact_socket(sock: socket.socket, size: int) -> bytes:
            buf = bytearray()
            while len(buf) < size:
                chunk = sock.recv(min(size - len(buf), 4096))
                if not chunk:
                    raise EOFError("Socket closed before receiving expected pre-upgrade bytes.")
                buf.extend(chunk)
            return bytes(buf)

        def _client() -> None:
            raw_sock: socket.socket | None = None
            chan: _ClientChannel | None = None
            try:
                if upgrade_mode:
                    raw_sock = socket.create_connection(("127.0.0.1", port), timeout=_ROUNDTRIP_TIMEOUT_SECONDS)
                    probe = _recv_exact_socket(raw_sock, len(_PRE_UPGRADE_SENTINEL))
                    assert probe == _PRE_UPGRADE_SENTINEL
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

        deadline = time.monotonic() + _ROUNDTRIP_TIMEOUT_SECONDS
        while accepted is None:
            if client_errors:
                thread.join(timeout=1.0)
                raise AssertionError(f"Connector client failed (upgrade_mode={upgrade_mode}): {client_errors[0]}") from client_errors[0]
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise config.ConnectionTimeoutError(f"Timed out waiting for connector client (upgrade_mode={upgrade_mode}).")
            try:
                accepted = listener.accept(timeout=min(_ACCEPT_POLL_SLICE_SECONDS, remaining))
            except config.ConnectionTimeoutError:
                continue

        if upgrade_mode:
            accepted.write(_PRE_UPGRADE_SENTINEL)

        server_transport = runtime.wrap_transport(accepted)
        server_transport.establish()
        server_transport.establish()

        for expected_outbound, reply in payloads:
            received = server_transport.read_exact(len(expected_outbound))
            assert received == expected_outbound
            server_transport.write(reply)

        thread.join(timeout=_ROUNDTRIP_TIMEOUT_SECONDS)
        assert not thread.is_alive(), f"Connector client thread hung (upgrade_mode={upgrade_mode})."
        assert not client_errors, f"Connector client failed (upgrade_mode={upgrade_mode}): {client_errors[0]}"
    finally:
        if server_transport is not None:
            server_transport.close()
        elif accepted is not None:
            accepted.close()
        listener.close()
        if thread is not None and thread.is_alive():
            thread.join(timeout=_ROUNDTRIP_TIMEOUT_SECONDS)


def assert_bash_connector_roundtrip[T: contract.ParsedArguments](
    transport_cls: type[contract.ITransportExtension[T]],
    *,
    options: Mapping[str, object] | None = None,
    test_socket_upgrade: bool = True,
) -> None:
    """Exercise a transport's rendered Bash FD-3 connector over loopback TCP.

    Verifies both STAGELESS (connector opens FD 3 itself) and, when supported,
    STAGED (pre-opened FD 3 carrying pre-upgrade probe bytes).
    """

    if os.name != "posix" or shutil.which("bash") is None:
        pytest.skip("Bash FD-3 roundtrip verification requires POSIX bash.")

    modes: list[bool] = [False]
    if test_socket_upgrade and transport_cls.supports_socket_upgrade:
        modes.append(True)

    for upgrade_mode in modes:
        _run_bash_connector_roundtrip_mode(transport_cls, options=options, upgrade_mode=upgrade_mode)


def _run_bash_connector_roundtrip_mode[T: contract.ParsedArguments](
    transport_cls: type[contract.ITransportExtension[T]],
    *,
    options: Mapping[str, object] | None,
    upgrade_mode: bool,
) -> None:
    """Execute one bidirectional loopback TCP round-trip for a transport Bash connector."""

    parsed_opts = transport_cls.extract_options(options or {})
    probe_cfg = transport_cls.build_config("127.0.0.1", 0, parsed_opts)
    listener = transport_cls.build_runtime(probe_cfg).create_listener()
    accepted: contract.ITransport | None = None
    server_transport: contract.ITransport | None = None
    proc: subprocess.Popen[bytes] | None = None

    try:
        port = listener.local_port
        runtime_cfg = transport_cls.build_config("127.0.0.1", port, parsed_opts)
        runtime = transport_cls.build_runtime(runtime_cfg)
        connector_source = runtime.render_client_connector(config.TargetRuntime.BASH.value, host="127.0.0.1", port=port)

        ping_text = _BASH_CLIENT_PING.decode("ascii")
        pong_len = len(_BASH_SERVER_PONG)
        pre_upgrade_lines = (
            f'exec 3<>"/dev/tcp/127.0.0.1/{port}" || exit 3\nIFS= read -r -u 3 probe || exit 4\n[ "$probe" = "STAGE1_PROBE" ] || exit 5\n'
            if upgrade_mode
            else ""
        )
        script = (
            f"{pre_upgrade_lines}"
            f"{connector_source}\n"
            f'printf "%s" "{ping_text}" >&3\n'
            f"IFS= read -r -n {pong_len} -u 3 reply || exit 2\n"
            'printf "%s" "$reply"'
        )

        proc = subprocess.Popen(["bash", "-c", script], stdout=subprocess.PIPE, stderr=subprocess.PIPE, close_fds=True)

        deadline = time.monotonic() + _ROUNDTRIP_TIMEOUT_SECONDS
        while accepted is None:
            if proc.poll() is not None:
                _, stderr = proc.communicate(timeout=1.0)
                raise AssertionError(
                    f"Bash connector exited early (rc={proc.returncode}, upgrade_mode={upgrade_mode}): {stderr.decode('utf-8', errors='replace')}"
                )
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise config.ConnectionTimeoutError(f"Timed out waiting for Bash connector (upgrade_mode={upgrade_mode}).")
            try:
                accepted = listener.accept(timeout=min(_ACCEPT_POLL_SLICE_SECONDS, remaining))
            except config.ConnectionTimeoutError:
                continue

        if upgrade_mode:
            accepted.write(_PRE_UPGRADE_SENTINEL)

        server_transport = runtime.wrap_transport(accepted)
        server_transport.establish()
        server_transport.establish()

        received = server_transport.read_exact(len(_BASH_CLIENT_PING))
        assert received == _BASH_CLIENT_PING
        server_transport.write(_BASH_SERVER_PONG)

        stdout, stderr = proc.communicate(timeout=_ROUNDTRIP_TIMEOUT_SECONDS)
        assert proc.returncode == 0, f"Bash connector failed (upgrade_mode={upgrade_mode}): {stderr.decode('utf-8', errors='replace')}"
        assert stdout == _BASH_SERVER_PONG
    finally:
        if server_transport is not None:
            server_transport.close()
        elif accepted is not None:
            accepted.close()
        listener.close()
        if proc is not None and proc.poll() is None:
            proc.kill()
            proc.wait(timeout=_ROUNDTRIP_TIMEOUT_SECONDS)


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
    ) -> None:
        """Run full implant contract invariant suite against real bundled launchers."""

        assert_conforms_to_implant(
            implant_class,
            sample_options=sample_options,
        )


class TransportConformanceTestSuite[T: contract.ParsedArguments]:
    """Base pytest test suite for verifying full contract conformance of a wire transport."""

    supports_loopback_roundtrip: bool = True
    """Set to False only for synthetic in-memory transport doubles without socket listeners."""

    @pytest.fixture
    def transport_class(self) -> type[contract.ITransportExtension[T]]:
        """Subclasses must override this to provide the transport extension class under test."""

        raise NotImplementedError

    @pytest.fixture
    def sample_options(self) -> Mapping[str, object]:
        """Optional custom option mapping for the transport."""

        return {}

    def test_transport_metadata(self, transport_class: type[contract.ITransportExtension[T]]) -> None:
        """Verify transport defines valid name, description, version, and supported_runtimes."""

        assert isinstance(transport_class.name, str) and transport_class.name.strip()
        assert isinstance(transport_class.description, str)
        assert isinstance(transport_class.version, str)
        assert transport_class.options_type is not None
        assert isinstance(transport_class.supported_runtimes, frozenset)
        assert len(transport_class.supported_runtimes) > 0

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

    def test_python_connector_roundtrip(
        self,
        transport_class: type[contract.ITransportExtension[T]],
        sample_options: Mapping[str, object],
    ) -> None:
        """Verify Python connector roundtrips multi-chunk payloads over loopback TCP."""

        if not self.supports_loopback_roundtrip or config.TargetRuntime.PYTHON.value not in transport_class.supported_runtimes:
            return

        assert_python_connector_roundtrip(transport_class, options=sample_options)

    def test_bash_connector_roundtrip(
        self,
        transport_class: type[contract.ITransportExtension[T]],
        sample_options: Mapping[str, object],
    ) -> None:
        """Verify Bash FD-3 connector roundtrips bytes over loopback TCP."""

        if not self.supports_loopback_roundtrip or config.TargetRuntime.BASH.value not in transport_class.supported_runtimes:
            return

        assert_bash_connector_roundtrip(transport_class, options=sample_options)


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
