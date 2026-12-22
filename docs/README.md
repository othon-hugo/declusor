# Declusor Documentation

Reference guides for the protocol and runtime concepts used by Declusor.

## Guides

- [Channel Types](guides/channel-type.md): logical lanes in multiplexed sessions.
- [Compatibility](guides/compatibility.md): how Implants and Transports negotiate M x N compatibility.
- [Creating a Plugin](guides/creating-a-plugin.md): step-by-step walkthrough for scaffolding, testing, and loading new implants and transports.
- [Execution Modes](guides/execution-mode.md): interfaces exposed by the session engine.
- [Framing Modes](guides/framing-mode.md): boundaries and wire formats for command responses.
- [Launcher Delivery](guides/launcher-delivery.md): staged, stageless, and output delivery options.
- [Implant Assets](guides/implant-asset.md): target-side launchers, ACL standard libraries, and module hierarchies.
- [Session Commands](guides/session-commands.md): protected core routes, official routes, autocompletion modes, and file transfer contracts.
- [Transport Layers](guides/transport-layer.md): composable obfuscation, authentication, and encryption layers.

## Status Vocabulary

- **Available**: supported by the built-in CLI and runtime.
- **Programmatic**: available through the Python API but not exposed as a default CLI option.
- **Upcoming**: planned, but not implemented yet.
- **Extensible**: reserved for custom implementations.

Protocol documents describe the current built-in behavior. Planned features are
marked explicitly and should not be treated as available security guarantees.

## Community & Contributing

- [Contributing Guide](CONTRIBUTING.md): 5-minute quickstart, coding invariants, testing guidelines, and PR checklist.
- [Architecture Specification](ARCHITECTURE.md): layered clean architecture, dependency flow, and design rationale.
