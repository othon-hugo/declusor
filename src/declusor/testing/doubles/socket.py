"""In-memory socket double simulating network stream byte transfers."""

from collections import deque
from typing import Self


class DummySocket:
    """Fully-typed fake socket object simulating OS transport without system resources."""

    def __init__(
        self,
        incoming_bytes: bytes = b"",
        peer_name: tuple[str, int] = ("127.0.0.1", 9000),
        fileno_val: int = 42,
        *,
        sock_name: tuple[str, int] = ("127.0.0.1", 4444),
        timeout: float | None = None,
    ) -> None:
        """Initialize socket double with simulated incoming bytes and peer/local addresses."""

        self._incoming: bytearray = bytearray(incoming_bytes)
        self.recv_chunks: deque[bytes] = deque()
        self._sent: bytearray = bytearray()
        self.peer_name: tuple[str, int] | str = peer_name
        self.sock_name: tuple[str, int] | str = sock_name
        self.fileno_val: int = fileno_val
        self.closed: bool = False
        self.timeout: float | None = timeout
        self.sendall_calls: list[bytes] = []
        self.send_calls: list[bytes] = []
        self.recv_calls: list[int] = []
        self.close_calls: int = 0
        self.shutdown_calls: list[int] = []
        self.settimeout_calls: list[float | None] = []
        self.sendall_error: BaseException | None = None
        self.send_error: BaseException | None = None
        self.recv_error: BaseException | None = None
        self.shutdown_error: BaseException | None = None
        self.close_error: BaseException | None = None
        self.getpeername_error: BaseException | None = None
        self.getsockname_error: BaseException | None = None
        self.gettimeout_error: BaseException | None = None
        self.settimeout_error: BaseException | None = None

    @property
    def shutdown_called(self) -> bool:
        """Return True if shutdown() has been invoked at least once."""

        return bool(self.shutdown_calls)

    @property
    def sent_bytes(self) -> bytes:
        """Return all bytes accumulated via send or sendall."""

        return bytes(self._sent)

    def feed(self, data: bytes) -> None:
        """Enqueue simulated incoming data to be read via recv."""

        self._incoming.extend(data)

    def feed_recv_chunks(self, *chunks: bytes) -> None:
        """Enqueue individual chunk frames to be returned by successive recv() calls."""

        self.recv_chunks.extend(chunks)

    def recv(self, bufsize: int, /) -> bytes:
        """Read up to bufsize bytes from incoming buffer or pop pre-staged chunk."""

        self.recv_calls.append(bufsize)

        if self.recv_error is not None:
            raise self.recv_error

        if self.recv_chunks:
            chunk = self.recv_chunks.popleft()
            if len(chunk) > bufsize:
                self.recv_chunks.appendleft(chunk[bufsize:])
                return chunk[:bufsize]
            return chunk

        chunk = bytes(self._incoming[:bufsize])

        del self._incoming[:bufsize]

        return chunk

    def sendall(self, data: bytes, /) -> None:
        """Record all sent bytes and transmit to sent buffer."""

        if self.sendall_error is not None:
            raise self.sendall_error

        self.sendall_calls.append(data)
        self._sent.extend(data)

    def send(self, data: bytes, /) -> int:
        """Record all sent bytes and return count."""

        if self.send_error is not None:
            raise self.send_error

        self.send_calls.append(data)
        self._sent.extend(data)

        return len(data)

    def getpeername(self) -> tuple[str, int] | str:
        """Return configured peer address tuple or raise ``getpeername_error``."""

        if self.getpeername_error is not None:
            raise self.getpeername_error

        return self.peer_name

    def getsockname(self) -> tuple[str, int] | str:
        """Return configured local bound address tuple or raise ``getsockname_error``."""

        if self.getsockname_error is not None:
            raise self.getsockname_error

        return self.sock_name

    def settimeout(self, timeout: float | None, /) -> None:
        """Set timeout value and record call, or raise ``settimeout_error``."""

        if self.settimeout_error is not None:
            raise self.settimeout_error

        self.timeout = timeout
        self.settimeout_calls.append(timeout)

    def close(self) -> None:
        """Mark socket as closed, record invocation, and optionally raise ``close_error``."""

        self.close_calls += 1
        self.closed = True

        if self.close_error is not None:
            raise self.close_error

    def shutdown(self, how: int, /) -> None:
        """Simulate socket shutdown."""

        if self.shutdown_error is not None:
            raise self.shutdown_error

        self.shutdown_calls.append(how)

    def gettimeout(self) -> float | None:
        """Return configured socket timeout or raise ``gettimeout_error``."""

        if self.gettimeout_error is not None:
            raise self.gettimeout_error

        return self.timeout

    def fileno(self) -> int:
        """Return configured fake file descriptor."""

        return self.fileno_val

    def __enter__(self) -> Self:
        """Enter context manager, returning self."""

        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: object,
    ) -> None:
        """Exit context manager, closing simulated socket."""

        self.close()
