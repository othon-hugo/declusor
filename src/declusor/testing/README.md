# Testing SDK Package

The **testing** package provides Declusor's first-class, mock-free testing SDK: typed test doubles, factory helpers, pytest fixtures, and reusable conformance suites for both **Implants** and **Transports**.

## Modules

| Module          | Responsibility                                                                                |
| --------------- | --------------------------------------------------------------------------------------------- |
| `conformance`   | Reusable conformance suites (`ImplantConformanceTestSuite`, `TransportConformanceTestSuite`, `InteractiveShellTestSuite`) and `assert_python_connector_roundtrip` |
| `doubles`       | Deterministic, fully-typed in-memory doubles (`DummyEntryPoint`, `DummyTransportLayer`, `MemoryTransport`, `DummySocket`, etc.) for all domain contracts |
| `factories`     | Factory builders (`create_test_session`, `create_implant_filesystem`, `make_dummy_implant`, `make_dummy_transport`, `create_memory_transport_pair`, etc.) |
| `pytest_plugin` | Auto-registered pytest fixtures (`dummy_implant`, `dummy_transport_extension`, `memory_transport_pair`, etc.) with automatic teardown |

## Design Principles

1. **Zero Dynamic Mocks**: every domain interface has a typed, deterministic test double.
2. **Symmetric Conformance Verification**: external implant and transport packages verify contract compliance with a single fixture class.
3. **Optional Runtime Loading**: `declusor.testing` is lazily loaded from `declusor.__init__`, keeping production installations free of `pytest`.
