"""Pytest plugin registering common Declusor fixtures and test hooks."""

from collections.abc import Generator

import pytest

from declusor import contract
from declusor.testing import doubles

from .factories import (
    create_dummy_implant_config,
    create_dummy_session_config,
    create_dummy_transport_config,
    create_test_session,
)


@pytest.fixture
def dummy_view() -> doubles.DummyView:
    """Provide a fresh in-memory doubles.DummyView."""

    return doubles.DummyView()


@pytest.fixture
def dummy_input_source() -> doubles.DummyInputSource:
    """Provide a fresh in-memory doubles.DummyInputSource."""

    return doubles.DummyInputSource()


@pytest.fixture
def dummy_readline() -> doubles.DummyReadlineAdapter:
    """Provide a fresh doubles.DummyReadlineAdapter."""

    return doubles.DummyReadlineAdapter()


@pytest.fixture
def dummy_renderer() -> doubles.DummyOperationRenderer:
    """Provide a fresh doubles.DummyOperationRenderer."""

    return doubles.DummyOperationRenderer()


@pytest.fixture
def dummy_connection(dummy_renderer: doubles.DummyOperationRenderer) -> doubles.DummyConnection:
    """Provide a fresh doubles.DummyConnection backed by dummy_renderer."""

    return doubles.DummyConnection(client=dummy_renderer, initial_state=contract.ConnectionState.CONNECTED)


@pytest.fixture
def dummy_file_store() -> doubles.DummyImplantFileStore:
    """Provide a fresh doubles.DummyImplantFileStore."""

    return doubles.DummyImplantFileStore()


@pytest.fixture
def test_session(
    dummy_connection: doubles.DummyConnection,
    dummy_view: doubles.DummyView,
    dummy_input_source: doubles.DummyInputSource,
    dummy_file_store: doubles.DummyImplantFileStore,
) -> contract.SessionContext:
    """Provide a SessionContext wired to isolated test doubles."""

    return create_test_session(
        connection=dummy_connection,
        view=dummy_view,
        input_source=dummy_input_source,
        files=dummy_file_store,
    )


@pytest.fixture
def dummy_runtime(dummy_file_store: doubles.DummyImplantFileStore) -> doubles.DummyImplantRuntime:
    """Provide a fresh doubles.DummyImplantRuntime."""

    return doubles.DummyImplantRuntime(file_store=dummy_file_store)


@pytest.fixture
def dummy_implant() -> Generator[type[doubles.DummyImplant], None, None]:
    """Provide a clean doubles.DummyImplant class with isolated static state."""

    doubles.DummyImplant.reset()
    yield doubles.DummyImplant
    doubles.DummyImplant.reset()


@pytest.fixture
def dummy_transport_extension() -> Generator[type[doubles.DummyTransportExtension], None, None]:
    """Provide a clean doubles.DummyTransportExtension class with isolated static state."""

    doubles.DummyTransportExtension.reset()
    yield doubles.DummyTransportExtension
    doubles.DummyTransportExtension.reset()


@pytest.fixture
def dummy_router() -> doubles.DummyRouter:
    """Provide a fresh doubles.DummyRouter."""

    return doubles.DummyRouter()


@pytest.fixture
def dummy_socket() -> doubles.DummySocket:
    """Provide a fresh doubles.DummySocket."""

    return doubles.DummySocket()


@pytest.fixture
def dummy_implant_config() -> contract.ImplantConfig[contract.ParsedArguments]:
    """Provide a standard test ImplantConfig."""

    return create_dummy_implant_config()


@pytest.fixture
def dummy_transport_config() -> contract.TransportConfig[contract.ParsedArguments]:
    """Provide a standard test TransportConfig."""

    return create_dummy_transport_config()


@pytest.fixture
def dummy_session_config() -> contract.SessionConfig:
    """Provide a standard test SessionConfig."""

    return create_dummy_session_config()


@pytest.fixture
def dummy_transport() -> doubles.DummyTransport:
    """Provide a fresh doubles.DummyTransport."""

    return doubles.DummyTransport()


@pytest.fixture
def memory_transport_pair() -> Generator[tuple[doubles.MemoryTransport, doubles.MemoryTransport], None, None]:
    """Provide a linked pair of in-memory transports with deterministic teardown."""

    client, server = doubles.create_memory_transport_pair()

    try:
        yield client, server
    finally:
        client.close()
        server.close()


@pytest.fixture
def memory_transport_listener() -> Generator[doubles.MemoryTransportListener, None, None]:
    """Provide a fresh doubles.MemoryTransportListener with deterministic teardown."""

    listener = doubles.MemoryTransportListener()

    try:
        yield listener
    finally:
        listener.close()


@pytest.fixture
def dummy_session_runner() -> doubles.DummySessionRunner:
    """Provide a fresh doubles.DummySessionRunner."""

    return doubles.DummySessionRunner()


@pytest.fixture
def dummy_app() -> Generator[doubles.DummyApplication, None, None]:
    """Provide a fresh doubles.DummyApplication with clean DummyImplant and DummyTransportExtension."""

    doubles.DummyImplant.reset()
    doubles.DummyTransportExtension.reset()
    declusor_app = doubles.DummyApplication()
    declusor_app.implant_manager.register(doubles.DummyImplant)
    declusor_app.transport_manager.register(doubles.DummyTransportExtension)

    try:
        yield declusor_app
    finally:
        doubles.DummyImplant.reset()
        doubles.DummyTransportExtension.reset()


__all__ = [
    "dummy_app",
    "dummy_connection",
    "dummy_file_store",
    "dummy_implant",
    "dummy_implant_config",
    "dummy_input_source",
    "dummy_readline",
    "dummy_renderer",
    "dummy_router",
    "dummy_runtime",
    "dummy_session_config",
    "dummy_session_runner",
    "dummy_socket",
    "dummy_transport",
    "dummy_transport_config",
    "dummy_transport_extension",
    "dummy_view",
    "memory_transport_listener",
    "memory_transport_pair",
    "test_session",
]
