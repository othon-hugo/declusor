"""Shell socket client operation renderer translating opcodes to Bash syntax."""

from dataclasses import dataclass

from declusor import config, sdk, util


@dataclass(frozen=True)
class ShellSocketRenderer(sdk.BaseOperationRenderer):
    """Translates OperationCode values to Bash shell command strings.

    Composes primitive helper calls (storage, execution, encoding) into
    executable Bash shell statements evaluated by the client launcher. This
    renderer is pure data — it never performs I/O.
    """

    _supported_operations: frozenset[config.OperationCode] = sdk.ALL_OPERATION_CODES
    native_shebang_tokens: tuple[str, ...] = ("sh", "bash")

    def render_exec_command(self, command: str) -> str:
        """Render shell command execution statement."""

        return command.rstrip("\r\n")

    def render_exec_code(self, code: str) -> str:
        """Render shell code execution statement."""

        return code.rstrip("\r\n")

    def render_store_file(self, data_b64: str, target_path: str | None = None) -> str:
        """Render file storage statement decoding base64 payload."""

        if target_path:
            return f"decode_b64 {util.quote(data_b64)} | store_file {util.quote(target_path)}"

        return f"decode_b64 {util.quote(data_b64)} | store_file"

    def render_read_file(self, remote_path: str) -> str:
        """Render remote file read statement emitting framed base64 output."""

        return f"read_file {util.quote(remote_path)}"

    def render_source_execution(self, source_code: str, *args: str) -> str:
        """Render in-memory shell source execution statement."""

        data_b64 = util.convert_to_base64(source_code.encode("utf-8"))
        extra_args = (" " + " ".join(util.quote(arg) for arg in args)) if args else ""

        return f'execute_source "$(decode_b64 {util.quote(data_b64)})"{extra_args}'

    def render_binary_execution(self, data_b64: str, *args: str) -> str:
        """Render encoded binary execution statement with ephemeral cleanup."""

        extra_args = (" " + " ".join(util.quote(arg) for arg in args)) if args else ""

        return f'execute_binary --cleanup "$(decode_b64 {util.quote(data_b64)} | store_file)"{extra_args}'
