# Testing SDK Package

The **testing** package provides Declusor's first-class, mock-free testing SDK: typed test doubles, factory helpers, pytest fixtures, and reusable conformance suites for both **Implants** and **Transports**.

## Modules

| Module          | Responsibility                                                                                |
| --------------- | --------------------------------------------------------------------------------------------- |
| `conformance`   | Reusable conformance suites (`ImplantConformanceTestSuite`, `TransportConformanceTestSuite`, `InteractiveShellTestSuite`) |
| `doubles`       | Deterministic, fully-typed in-memory doubles for all domain contracts                         |
| `factories`     | Factory builders for `SessionContext`, `ImplantConfig`, `TransportConfig`, and `SessionConfig` |
| `pytest_plugin` | Auto-registered pytest fixtures (`dummy_implant`, `dummy_transport_extension`, etc.)          |

## Design Principles

1. **Zero Dynamic Mocks**: every domain interface has a typed, deterministic test double.
2. **Symmetric Conformance Verification**: external implant and transport packages verify contract compliance with a single fixture class.
3. **Optional Runtime Loading**: `declusor.testing` is lazily loaded from `declusor.__init__`, keeping production installations free of `pytest`.
