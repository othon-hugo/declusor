# Controller Package

The **controller** package translates user requests into application actions
and results. Controllers delegate to command objects when an operation needs
execution and may also handle routing, help, or lifecycle signals directly.

## Modules

| Module     | Responsibility                                                 |
| ---------- | -------------------------------------------------------------- |
| `clear`    | Clear the operator console output via `IView`                  |
| `command`  | Execute a shell command remotely                               |
| `download` | Download a remote file to the local filesystem                 |
| `eval`     | Evaluate native code in the remote client runtime              |
| `execute`  | Execute a local script remotely                                |
| `exit`     | Request session termination                                    |
| `help`     | Build the help controller                                      |
| `info`     | Display active session metadata via `IView`                    |
| `load`     | Load an operator-selected module from the implant's file store |
| `shell`    | Open an interactive shell session                              |
| `upload`   | Upload a local file remotely                                   |

## Design Principles

1. **Thin Controllers**: business logic belongs in command objects.
2. **Dependency Injection**: controllers depend on interfaces, not concrete transports.
3. **Error Propagation**: domain exceptions propagate to the prompt loop.
