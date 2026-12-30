"""Python socket client operation renderer translating opcodes to Python syntax."""

from dataclasses import dataclass

from declusor import config, sdk


@dataclass(frozen=True)
class PySocketRenderer(sdk.BaseOperationRenderer):
    """Translates OperationCode values to Python function call syntax.

    Composes primitive helper calls (storage, execution, encoding) into
    executable Python statements evaluated by the client launcher. This renderer
    is pure data — it never performs I/O.
    """

    _supported_operations: frozenset[config.OperationCode] = sdk.ALL_OPERATION_CODES
    native_shebang_tokens: tuple[str, ...] = ("python",)

    def render_exec_command(self, command: str) -> str:
        """Render system command execution statement."""

        cleaned = command.rstrip("\r\n")

        return f"execute_system_command({cleaned!r})"

    def render_exec_code(self, code: str) -> str:
        """Render Python source code execution statement."""

        return f"execute_source({code!r})"

    def render_store_file(self, data_b64: str, target_path: str | None = None) -> str:
        """Render file storage statement decoding base64 payload."""

        if target_path:
            return f"store_file(decode_base64({data_b64!r}), {target_path!r})"

        return f"store_file(decode_base64({data_b64!r}))"

    def render_read_file(self, remote_path: str) -> str:
        """Render remote file read statement emitting framed base64 output."""

        return f"read_file({remote_path!r})"

    def render_source_execution(self, source_code: str, *args: str) -> str:
        """Render in-memory Python source execution statement."""

        if args:
            argv = ["<remote>", *args]
            return f"execute_source({source_code!r}, argv={argv!r})"

        return f"execute_source({source_code!r})"

    def render_binary_execution(self, data_b64: str, *args: str) -> str:
        """Render encoded binary execution statement with ephemeral cleanup."""

        if args:
            extra = ", " + ", ".join(repr(arg) for arg in args)
            return f"execute_binary(store_file(decode_base64({data_b64!r})){extra}, cleanup=True)"

        return f"execute_binary(store_file(decode_base64({data_b64!r})), cleanup=True)"
