"""Unit tests for TcpListener.

Note: TcpListener is the concrete network adapter implementing contract.ITransportListener
by instantiating socket.socket(AF_INET, SOCK_STREAM). In accordance with the controlled resource
boundary in tests/README.md,
loopback sockets (127.0.0.1 on ephemeral port 0) are used with deterministic fixture teardown
because TcpListener directly bridges the OS socket kernel API to the Declusor transport layer.
"""

import socket
from collections.abc import Generator

import pytest

from declusor import config, transport


@pytest.fixture
def tcp_listener() -> Generator[transport.TcpListener, None, None]:
    """Provide an active loopback TcpListener with deterministic cleanup."""

    listener = transport.TcpListener("127.0.0.1", 0)
    try:
        yield listener
    finally:
        listener.close()


@pytest.fixture
def client_socket() -> Generator[socket.socket, None, None]:
    """Provide a client socket with deterministic cleanup."""

    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        yield sock
    finally:
        sock.close()


class TestTcpListenerLifecycle:
    """Tests for TcpListener initialization, binding, and lifecycle management."""

    @pytest.mark.parametrize("port", [-1, 65536])
    def test_tcp_listener_init__out_of_range_port__raises_value_error(self, port: int) -> None:
        """Reject invalid port values before opening a socket."""

        with pytest.raises(ValueError, match="Port must be between 0 and 65535"):
            transport.TcpListener("127.0.0.1", port)

    @pytest.mark.parametrize("backlog", [0, -1])
    def test_tcp_listener_init__non_positive_backlog__raises_value_error(self, backlog: int) -> None:
        """Reject invalid connection backlog values before opening a socket."""

        with pytest.raises(ValueError, match="Backlog must be positive"):
            transport.TcpListener("127.0.0.1", 0, backlog)

    @pytest.mark.parametrize("backlog", [True, False, 1.5, "5"])
    def test_tcp_listener_init__non_integer_or_bool_backlog__raises_type_error(self, backlog: object) -> None:
        """Reject boolean and non-integer backlog values before opening a socket."""

        with pytest.raises(TypeError, match="Backlog must be an integer"):
            transport.TcpListener("127.0.0.1", 0, backlog)  # type: ignore[arg-type]

    def test_bind_first_address__non_os_error_after_socket_creation__closes_candidate_socket(
        self,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Non-OSError exceptions after socket creation must still close the candidate socket."""

        from declusor.transport import tcp_listener as listener_module

        created: list[socket.socket] = []
        real_socket = socket.socket

        def tracking_socket(
            family: socket.AddressFamily | int = -1,
            type: socket.SocketKind | int = -1,
            proto: int = -1,
            fileno: int | None = None,
        ) -> socket.socket:
            sock = real_socket(family, type, proto, fileno)
            created.append(sock)
            return sock

        monkeypatch.setattr(socket, "socket", tracking_socket)
        addresses = socket.getaddrinfo("127.0.0.1", 0, type=socket.SOCK_STREAM, flags=socket.AI_PASSIVE)

        with pytest.raises(OverflowError):
            listener_module._bind_first_address(addresses, host="127.0.0.1", port=0, backlog=2**100)

        assert created
        assert all(sock.fileno() == -1 for sock in created)

    def test_tcp_listener_init__ephemeral_port__binds_and_retrieves_assigned_port(self, tcp_listener: transport.TcpListener) -> None:
        """Verify binding with port=0 assigns an active OS ephemeral port."""

        assert not tcp_listener.is_closed
        assert tcp_listener.port > 0
        assert tcp_listener.local_port == tcp_listener.port

    def test_tcp_listener_init__custom_int_subclass_port__binds_successfully(self) -> None:
        """Verify custom int subclass (such as parser Port) binds without CPython socket errors."""

        class CustomPort(int):
            pass

        class CustomHost(str):
            pass

        listener = transport.TcpListener(CustomHost("127.0.0.1"), CustomPort(0))
        try:
            assert not listener.is_closed
            assert listener.port > 0
        finally:
            listener.close()

    def test_tcp_listener_init__port_already_in_use__raises_connection_error(self) -> None:
        """Verify binding an already-occupied port raises ConnectionError without privilege assumptions."""

        primary = transport.TcpListener("127.0.0.1", 0)

        try:
            with pytest.raises(config.ConnectionError, match=f"Failed to bind TCP listener on 127.0.0.1:{primary.port}") as exc_info:
                transport.TcpListener("127.0.0.1", primary.port)

            assert "port already in use; try another port" in str(exc_info.value)
            assert isinstance(exc_info.value.__cause__, OSError)
        finally:
            primary.close()

    def test_tcp_listener_init__invalid_hostname__raises_connection_error(self) -> None:
        """Verify attempting to bind an unresolvable hostname raises ConnectionError."""

        with pytest.raises(config.ConnectionError, match="Failed to bind TCP listener") as exc_info:
            transport.TcpListener("999.999.999.999", 0)

        assert isinstance(exc_info.value.__cause__, OSError)

    def test_format_bind_hint__eperm_and_eaddrnotavail__returns_actionable_guidance(self) -> None:
        """Bind hints provide actionable advice for EPERM and EADDRNOTAVAIL socket failures."""

        import errno

        from declusor.transport import tcp_listener as listener_module

        eperm_hint = listener_module._format_bind_hint(OSError(errno.EPERM, "Operation not permitted"))
        assert "permission denied" in eperm_hint
        assert ">= 1024" in eperm_hint

        unavail_hint = listener_module._format_bind_hint(OSError(errno.EADDRNOTAVAIL, "Cannot assign requested address"))
        assert "address not available" in unavail_hint
        assert "0.0.0.0" in unavail_hint

    def test_tcp_listener_init__gaierror_unresolvable_host__includes_resolution_hint(
        self,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """DNS resolution failures include an actionable hostname resolution hint."""

        def fail_getaddrinfo(*args: object, **kwargs: object) -> list[object]:
            raise socket.gaierror(-2, "Name or service not known")

        monkeypatch.setattr(socket, "getaddrinfo", fail_getaddrinfo)

        with pytest.raises(config.ConnectionError, match="hostname could not be resolved"):
            transport.TcpListener("nonexistent.invalid", 4444)

    def test_tcp_listener_properties__bound_listener__returns_host_port_and_endpoint(self, tcp_listener: transport.TcpListener) -> None:
        """Verify host, port, and local_endpoint properties return accurate descriptions."""

        assert tcp_listener.host == "127.0.0.1"
        assert tcp_listener.port > 0
        assert tcp_listener.local_endpoint == f"127.0.0.1:{tcp_listener.port}"

    def test_tcp_listener_is_closed__open_and_closed__reports_correct_state(self, tcp_listener: transport.TcpListener) -> None:
        """Verify is_closed accurately tracks listener lifecycle."""

        assert not tcp_listener.is_closed
        tcp_listener.close()
        assert tcp_listener.is_closed

    def test_tcp_listener_close__open_listener__closes_socket_and_marks_is_closed(self, tcp_listener: transport.TcpListener) -> None:
        """Verify close marks listener as closed and releases socket."""

        tcp_listener.close()

        assert tcp_listener.is_closed

    def test_tcp_listener_close__repeated_calls__is_idempotent(self, tcp_listener: transport.TcpListener) -> None:
        """Verify multiple calls to close do not raise an error."""

        tcp_listener.close()
        tcp_listener.close()

        assert tcp_listener.is_closed

    def test_tcp_listener_context_manager__exit__closes_listener(self) -> None:
        """Verify context manager automatically closes the listener on exit."""

        with transport.TcpListener("127.0.0.1", 0) as listener:
            assert not listener.is_closed

        assert listener.is_closed


class TestTcpListenerAccept:
    """Tests for incoming connection acceptance and timeout handling."""

    def test_tcp_listener_accept__already_closed_listener__raises_connection_closed(self, tcp_listener: transport.TcpListener) -> None:
        """Verify accept raises ConnectionClosed when invoked on a closed listener."""

        tcp_listener.close()

        with pytest.raises(config.ConnectionClosed, match="Cannot accept on closed listener"):
            tcp_listener.accept(timeout=0.1)

    def test_tcp_listener_accept__timeout_expired__raises_connection_timeout_error(self, tcp_listener: transport.TcpListener) -> None:
        """Verify accept raises ConnectionTimeoutError when timeout expires with no connection."""

        with pytest.raises(config.ConnectionTimeoutError, match="Timed out after 0.05s") as exc_info:
            tcp_listener.accept(timeout=0.05)

        assert isinstance(exc_info.value.__cause__, TimeoutError)

    def test_tcp_listener_accept__incoming_connection__returns_socket_transport(
        self,
        tcp_listener: transport.TcpListener,
        client_socket: socket.socket,
    ) -> None:
        """Verify accept receives incoming client and wraps into SocketTransport."""

        client_socket.connect(("127.0.0.1", tcp_listener.port))
        accepted = tcp_listener.accept(timeout=1.0)

        try:
            assert isinstance(accepted, transport.SocketTransport)
            assert not accepted.is_closed
        finally:
            accepted.close()

    def test_tcp_listener_accept__bidirectional_transmission__transfers_bytes_accurately(
        self,
        tcp_listener: transport.TcpListener,
        client_socket: socket.socket,
    ) -> None:
        """Verify bidirectional data transfer between client socket and accepted transport."""

        client_socket.connect(("127.0.0.1", tcp_listener.port))
        accepted = tcp_listener.accept(timeout=1.0)

        try:
            # Client sends to server
            client_socket.sendall(b"client hello")
            server_recv = accepted.read(1024)
            assert server_recv == b"client hello"

            # Server replies to client
            accepted.write(b"server welcome")
            client_recv = client_socket.recv(1024)
            assert client_recv == b"server welcome"
        finally:
            accepted.close()

    def test_configure_bind_options__windows_vs_posix__sets_exclusiveaddruse_or_reuseaddr(self) -> None:
        """Use SO_EXCLUSIVEADDRUSE on Windows and SO_REUSEADDR on POSIX platforms."""

        from declusor.transport import tcp_listener as listener_module

        class _RecordingSocket:
            def __init__(self) -> None:
                self.options: list[tuple[int, int, int]] = []

            def setsockopt(self, level: int, optname: int, value: int) -> None:
                self.options.append((level, optname, value))

        win_sock = _RecordingSocket()
        listener_module._configure_bind_options(
            win_sock,  # type: ignore[arg-type]
            family=socket.AF_INET,
            host="127.0.0.1",
            is_windows=True,
            exclusive_addr_opt=9999,
        )
        assert (socket.SOL_SOCKET, 9999, 1) in win_sock.options
        assert (socket.SOL_SOCKET, socket.SO_REUSEADDR, 1) not in win_sock.options

        posix_sock = _RecordingSocket()
        listener_module._configure_bind_options(
            posix_sock,  # type: ignore[arg-type]
            family=socket.AF_INET,
            host="127.0.0.1",
            is_windows=False,
            exclusive_addr_opt=9999,
        )
        assert (socket.SOL_SOCKET, socket.SO_REUSEADDR, 1) in posix_sock.options
        assert (socket.SOL_SOCKET, 9999, 1) not in posix_sock.options

    def test_configure_bind_options__ipv6_wildcard__disables_ipv6_v6only(self) -> None:
        """Disable IPV6_V6ONLY when binding IPv6 unspecified wildcard '::' and skip for '::1'."""

        from declusor.transport import tcp_listener as listener_module

        class _RecordingSocket:
            def __init__(self, *, reject_v6only: bool = False) -> None:
                self.options: list[tuple[int, int, int]] = []
                self._reject_v6only = reject_v6only

            def setsockopt(self, level: int, optname: int, value: int) -> None:
                if self._reject_v6only and level == socket.IPPROTO_IPV6 and optname == socket.IPV6_V6ONLY:
                    raise OSError("dual-stack unsupported")
                self.options.append((level, optname, value))

        wildcard_sock = _RecordingSocket()
        listener_module._configure_bind_options(
            wildcard_sock,  # type: ignore[arg-type]
            family=socket.AF_INET6,
            host="::",
            is_windows=False,
        )
        assert (socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0) in wildcard_sock.options

        # OS rejecting IPV6_V6ONLY must not fail binding.
        unsupported_sock = _RecordingSocket(reject_v6only=True)
        listener_module._configure_bind_options(
            unsupported_sock,  # type: ignore[arg-type]
            family=socket.AF_INET6,
            host="::",
            is_windows=False,
        )

        loopback_sock = _RecordingSocket()
        listener_module._configure_bind_options(
            loopback_sock,  # type: ignore[arg-type]
            family=socket.AF_INET6,
            host="::1",
            is_windows=False,
        )
        assert (socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0) not in loopback_sock.options

    def test_tcp_listener_accept__blocking_io_error_zero_timeout__raises_connection_timeout_error(
        self,
        tcp_listener: transport.TcpListener,
    ) -> None:
        """Non-blocking accept(timeout=0.0) with no pending client raises ConnectionTimeoutError."""

        with pytest.raises(config.ConnectionTimeoutError) as exc_info:
            tcp_listener.accept(timeout=0.0)

        assert isinstance(exc_info.value.__cause__, (TimeoutError, BlockingIOError))

    def test_tcp_listener__concurrent_close_during_accept__raises_connection_closed(self) -> None:
        """Closing a TcpListener while accept() is waiting raises ConnectionClosed cleanly."""

        import threading

        listener = transport.TcpListener("127.0.0.1", 0)
        accept_error: list[BaseException] = []

        def run_accept() -> None:
            try:
                listener.accept(timeout=2.0)
            except BaseException as exc:
                accept_error.append(exc)

        thread = threading.Thread(target=run_accept, daemon=True)
        thread.start()

        try:
            threading.Event().wait(0.05)
            listener.close()
            thread.join(timeout=2.0)
            assert not thread.is_alive()
            assert len(accept_error) == 1
            assert isinstance(accept_error[0], config.ConnectionClosed)
        finally:
            listener.close()
