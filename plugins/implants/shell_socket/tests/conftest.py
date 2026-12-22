"""Pytest configuration for shell_socket plugin tests."""

from pathlib import Path
from typing import Protocol

import pytest
from declusor import config, contract, testing

import declusor_shell_socket as shell_socket


class ShellConnectionFactory(Protocol):
    """Protocol for ShellSocketConnection factory fixtures."""

    def __call__(
        self,
        transport_connection: testing.DummyTransport | None = None,
        default_nonce: str | None = "test_nonce",
        buffer_size: int = shell_socket.ShellSocketConnection.DEFAULT_BUFFER_SIZE,
        timeout: float | None = config.DEFAULT_CONNECTION_TIMEOUT,
        connected: bool = False,
    ) -> tuple[shell_socket.ShellSocketConnection, testing.DummyTransport]: ...


@pytest.fixture
def make_shell_connection(tmp_path: Path) -> ShellConnectionFactory:
    """Helper factory for creating configured ShellSocketConnection instances."""

    def _create_connection(
        transport_connection: testing.DummyTransport | None = None,
        default_nonce: str | None = "test_nonce",
        buffer_size: int = shell_socket.ShellSocketConnection.DEFAULT_BUFFER_SIZE,
        timeout: float | None = config.DEFAULT_CONNECTION_TIMEOUT,
        connected: bool = False,
    ) -> tuple[shell_socket.ShellSocketConnection, testing.DummyTransport]:
        fs = testing.create_implant_filesystem(
            tmp_path,
            launchers={"shell_socket_client.sh": "$DECLUSOR_HOST:$DECLUSOR_PORT"},
        )
        trans = transport_connection or testing.DummyTransport(peer_address="127.0.0.1:9000")
        renderer = shell_socket.ShellSocketRenderer()
        files = shell_socket.ShellSocketProcessor(fs)

        conn = shell_socket.ShellSocketConnection(
            trans,
            renderer,
            files,
            buffer_size=buffer_size,
            fixed_nonce=default_nonce,
            timeout=timeout,
            initial_state=contract.ConnectionState.CONNECTED if connected else contract.ConnectionState.CREATED,
        )

        return (conn, trans)

    return _create_connection
