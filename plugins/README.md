# Declusor Plugins

This directory groups all built-in autonomous extension packages shipped with Declusor, organized by domain role:

- **[Implants](implants/README.md)** (`plugins/implants/`): Target-side client runtimes, launchers, and payload modules registered under the `declusor.implants` entry point group.
- **[Transports](transports/README.md)** (`plugins/transports/`): Bidirectional wire-protocol listeners, channels, and client connectors registered under the `declusor.transports` entry point group.

Each extension is an independent Python workspace package that communicates with Declusor strictly through domain contracts (`contract.IImplantExtension` and `contract.ITransportExtension`) and supports open M x N composition at runtime.
