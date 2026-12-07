# Utility Package

The **util** package provides stateless helper functions consumed across every layer of the application.

> [!NOTE]
> Depends only on Python standard library and `config` — zero circular dependencies.

## Modules

| Module        | Responsibility                                                    |
| ------------- | ----------------------------------------------------------------- |
| `abstract`    | Shared protocol and abstraction types for utility modules        |
| `clipboard`   | OSC 52 terminal sequence and system clipboard integration         |
| `concurrency` | Thread-based cooperative concurrency for the interactive shell    |
| `encoding`    | Data encoding, hashing, shell quoting, and template formatting    |
| `lang`        | Language-specific compilation, AST pruning, and runtime helpers   |
| `network`     | Context-manager socket listener with user-friendly error mapping  |
| `parsing`     | Custom `argparse` subclass and type-aware argument parsing        |
| `plugin`      | Dynamic entry discovery and module loading for autonomous plugins |
| `security`    | Path-traversal and file-extension guards                          |
| `storage`     | File loading and existence validation                             |

## Design Principles

1. **Statelessness**: all functions are pure or only depend on `config` constants.
2. **Single Purpose**: each function performs exactly one well-defined operation.
3. **Defensive Programming**: inputs are validated; errors raise domain exceptions such as `InvalidOperation` or `ConnectionError`.
4. **Type Safety**: all functions carry full type annotations.
