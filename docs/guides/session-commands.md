# Session Commands & Routes

Declusor organizes interactive REPL commands into **Core Routes** owned by the application and **Official Routes** composed with the active implant's route table.

## Route Hierarchy

Every active session registers two tiers of routes through `core.Application`:

1. **Protected Core Routes (`config.CoreRoute`)**: Registered unconditionally for every session and guarded by `config.PROTECTED_ROUTES` so implants cannot override them (`help`, `exit`, `clear`).
2. **Official Composable Routes (`config.OfficialRoute`)**: Canonical operation routes published in `core.OFFICIAL_ROUTES` that implants expose or customize (`load`, `command`, `eval`, `shell`, `upload`, `download`, `execute`, `info`).

Controllers are thin application handlers: they parse typed arguments via `IControllerRequest`, dispatch remote or local operations through `SessionContext.execute(ICommand)`, and return declarative lifecycle signals (`ControllerAction.CONTINUE` or `ControllerAction.TERMINATE`).

## Core Routes

| Command | Usage            | Lifecycle Signal | Description                                                               |
| :------ | :--------------- | :--------------- | :------------------------------------------------------------------------ |
| `help`  | `help [command]` | `CONTINUE`       | Lists all registered routes or prints detailed usage for one command.     |
| `exit`  | `exit`           | `TERMINATE`      | Terminates the active interactive session gracefully.                     |
| `clear` | `clear`          | `CONTINUE`       | Clears the operator console via `IView.clear()` (ANSI sequence, no fork). |

## Official Routes

| Command    | Usage                                  | Completion Mode | Operation Code | Description                                                                     |
| :--------- | :------------------------------------- | :-------------- | :------------- | :------------------------------------------------------------------------------ |
| `load`     | `load <module> [args...]`              | `MODULE_PATH`   | `LOAD_MODULE`  | Loads and runs a module from the active implant's `assets/modules/` store.      |
| `command`  | `command <command line>`               | `NONE`          | `EXEC_COMMAND` | Executes a shell command on the remote host and streams output.                 |
| `eval`     | `eval <code>`                          | `NONE`          | `EXEC_CODE`    | Evaluates native code directly in the remote client runtime (e.g. `py_socket`). |
| `shell`    | `shell`                                | `NONE`          | `EXEC_COMMAND` | Starts a bidirectional interactive remote shell session.                        |
| `upload`   | `upload <filepath> [destination]`      | `HOST_PATH`     | `STORE_FILE`   | Base64-encodes a local file and stores it on the remote target.                 |
| `download` | `download <remote_path> [destination]` | `NONE`          | `READ_FILE`    | Downloads a remote file and saves it atomically on the local host.              |
| `execute`  | `execute <filepath> [args...]`         | `HOST_PATH`     | `EXEC_FILE`    | Transmits and executes a local script or binary remotely.                       |
| `info`     | `info`                                 | `NONE`          | —              | Displays active local session metadata (`Implant`, `Transport`, `State`, etc.). |

## File Transfer Contracts (`upload` and `download`)

- **Upload (`STORE_FILE`)**: Reads a validated local file (up to `config.MAX_FILE_READ_BYTES`, 64 MiB), encodes it as Base64, and invokes the target helper `store_file`.
- **Download (`READ_FILE`)**: Invokes the target helper `read_file` which enforces the 64 MiB limit before Base64 encoding and emits a framed text response:
  - `OK:<base64>` on success (`OK:` for 0-byte files).
  - `ERR:<reason>` on missing files, directories, permission denials, or oversized files.
  - On the operator side, `DownloadFile` enforces the Base64-expanded wire ceiling, strictly decodes the payload without leaking raw bytes into `IView.write_binary_data()`, and writes the destination atomically via `util.save_file()` (sibling temp file + `os.replace` with rollback on failure).
