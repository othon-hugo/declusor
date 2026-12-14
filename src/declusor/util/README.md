# Utility Package

The **util** package provides shared utility functions, types, and abstractions used across the application.

> [!NOTE]
> Depends only on Python standard library and `config` — zero circular dependencies.

## Modules

| Module        | Responsibility                                                                   |
| ------------- | -------------------------------------------------------------------------------- |
| `abstract`    | Shared protocol and abstraction types for utility modules                        |
| `clipboard`   | OSC 52 terminal sequence and system clipboard integration                        |
| `concurrency` | Thread-based cooperative concurrency for the interactive shell                   |
| `encoding`    | Data encoding, hashing, shell quoting, and template formatting                   |
| `extension`   | Dynamic entry discovery and module loading for autonomous extensions             |
| `formatting`  | Pure key-value alignment, titled section rendering, duration, and socket endpoint formatters |
| `lang`        | Language-specific compilation, AST pruning, and runtime helpers                  |
| `parsing`     | Custom `argparse` subclass and type-aware argument parsing                       |
| `security`    | Path-traversal and file-extension guards                                         |
| `storage`     | Bounded file loading, existence validation, and atomic file saving (`save_file`) |

## Design Principles

1. **Focused Responsibilities**: utility modules group related helpers and abstractions around clear responsibilities.
2. **Statelessness**: functions are pure where practical or depend only on foundational configuration.
3. **Defensive Programming**: inputs are validated; errors raise domain exceptions such as `InvalidOperation` or `ConnectionError`.
4. **Type Safety**: all functions carry full type annotations.
