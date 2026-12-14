"""Unit tests verifying PySocketRenderer opcode translation into Python statements."""

from declusor import config, util

import declusor_py_socket as py_socket


class TestPySocketRenderer:
    """Verify operation command rendering and supported operations in PySocketRenderer."""

    def test_renderer__supported_operations__is_immutable_frozenset(self) -> None:
        """Verify supported operations set in PySocketRenderer contains expected opcodes."""

        renderer = py_socket.PySocketRenderer()
        assert isinstance(renderer.supported_operations, frozenset)
        assert renderer.supported_operations == frozenset(
            {
                config.OperationCode.EXEC_COMMAND,
                config.OperationCode.EXEC_CODE,
                config.OperationCode.EXEC_FILE,
                config.OperationCode.STORE_FILE,
                config.OperationCode.READ_FILE,
                config.OperationCode.LOAD_MODULE,
            }
        )

    def test_renderer__render_exec_file__renders_python_source_execution_call(self) -> None:
        """Verify EXEC_FILE opcode with Python source renders execute_source call."""

        renderer = py_socket.PySocketRenderer()
        source_b64 = util.convert_to_base64(b"print('hello')")
        rendered = renderer.render_operation_command(config.OperationCode.EXEC_FILE, source_b64)
        assert rendered == "execute_source(\"print('hello')\")"

    def test_renderer__render_exec_file__binary_payload__renders_binary_execution_with_cleanup(self) -> None:
        """Verify EXEC_FILE opcode with non-UTF8 binary renders execute_binary call with cleanup."""

        renderer = py_socket.PySocketRenderer()
        binary_payload = b"\x7fELF\x02\x01\x01\x00\xff\xfe\xfd\x80"
        binary_b64 = util.convert_to_base64(binary_payload)
        rendered = renderer.render_operation_command(config.OperationCode.EXEC_FILE, binary_b64)
        assert rendered == f"execute_binary(store_file(decode_base64({binary_b64!r})), cleanup=True)"

    def test_renderer__render_store_file__renders_store_file_call_with_destination(self) -> None:
        """Verify STORE_FILE opcode renders store_file call with destination path."""

        renderer = py_socket.PySocketRenderer()
        rendered = renderer.render_operation_command(config.OperationCode.STORE_FILE, "AAAA==", "/tmp/out")
        assert rendered == "store_file(decode_base64('AAAA=='), '/tmp/out')"

        rendered_no_dest = renderer.render_operation_command(config.OperationCode.STORE_FILE, "AAAA==")
        assert rendered_no_dest == "store_file(decode_base64('AAAA=='))"

    def test_renderer__render_read_file__renders_read_file_call(self) -> None:
        """Verify READ_FILE opcode renders read_file call with quoted remote path."""

        renderer = py_socket.PySocketRenderer()
        assert renderer.render_operation_command(config.OperationCode.READ_FILE, "/etc/hostname") == "read_file('/etc/hostname')"
        assert renderer.render_operation_command(config.OperationCode.READ_FILE) is None

    def test_renderer__render_operation_command__safely_escapes_special_characters(self) -> None:
        """Verify render_operation_command safely quotes arguments containing quotes and special characters."""

        renderer = py_socket.PySocketRenderer()
        rendered = renderer.render_operation_command(config.OperationCode.STORE_FILE, "payload", "path with 'quotes' & $vars")
        assert rendered == "store_file(decode_base64('payload'), \"path with 'quotes' & $vars\")"
        assert renderer.render_operation_command(config.OperationCode.EXEC_FILE) is None

        empty_renderer = py_socket.PySocketRenderer(_supported_operations=frozenset())
        assert empty_renderer.render_operation_command(config.OperationCode.STORE_FILE) is None

    def test_renderer__render_load_module__renders_python_source_execution_call(self) -> None:
        """Verify LOAD_MODULE opcode decodes module and renders execute_source call."""

        renderer = py_socket.PySocketRenderer()
        module_b64 = util.convert_to_base64(b"x = 42\nprint(x)")
        rendered = renderer.render_operation_command(config.OperationCode.LOAD_MODULE, module_b64)
        assert rendered == "execute_source('x = 42\\nprint(x)')"

    def test_renderer__render_exec_code__wraps_in_execute_source(self) -> None:
        """Verify EXEC_CODE opcode wraps code in execute_source call."""

        renderer = py_socket.PySocketRenderer()

        py_code = "import os\nprint(os.getpid())"
        assert renderer.render_operation_command(config.OperationCode.EXEC_CODE, py_code) == f"execute_source({py_code!r})"

        py_shebang = "#!/usr/bin/env python\nprint('hello')"
        assert renderer.render_operation_command(config.OperationCode.EXEC_CODE, py_shebang) == f"execute_source({py_shebang!r})"

        assert renderer.render_operation_command(config.OperationCode.EXEC_CODE) is None

    def test_renderer__render_exec_command__wraps_command_in_execute_system_command(self) -> None:
        """Verify EXEC_COMMAND deterministically wraps commands in execute_system_command."""

        renderer = py_socket.PySocketRenderer()

        for single_cmd in ("id", "pwd", "whoami", "ls"):
            assert renderer.render_operation_command(config.OperationCode.EXEC_COMMAND, single_cmd) == f"execute_system_command('{single_cmd}')"

        cmd = "uname -a && whoami"
        expected = "execute_system_command('uname -a && whoami')"
        assert renderer.render_operation_command(config.OperationCode.EXEC_COMMAND, cmd) == expected

        cmd_quotes = "echo 'hello world' \"nested\""
        expected_quotes = f"execute_system_command({cmd_quotes!r})"
        assert renderer.render_operation_command(config.OperationCode.EXEC_COMMAND, cmd_quotes) == expected_quotes

    def test_renderer__render_exec_command_empty__returns_empty_execute_system_command_call(self) -> None:
        """Verify EXEC_COMMAND with missing arguments returns None and empty string wraps empty call."""

        renderer = py_socket.PySocketRenderer()

        assert renderer.render_operation_command(config.OperationCode.EXEC_COMMAND) is None
        assert renderer.render_operation_command(config.OperationCode.EXEC_COMMAND, "") == "execute_system_command('')"

    def test_renderer__render_exec_command__backslashes_compile_cleanly(self) -> None:
        """Verify EXEC_COMMAND with backslashes and mixed quotes produces valid Python syntax."""

        renderer = py_socket.PySocketRenderer()
        cmd = r"""printf 'a\nb' && echo "c\\d" """
        rendered = renderer.render_operation_command(config.OperationCode.EXEC_COMMAND, cmd)
        assert rendered is not None
        compile(rendered, "<test>", "exec")

    def test_renderer__render_exec_file__forwards_extra_args_for_source_and_binary(self) -> None:
        """Verify EXEC_FILE and LOAD_MODULE forward extra positional arguments."""

        renderer = py_socket.PySocketRenderer()
        source_b64 = util.convert_to_base64(b"import sys; print(sys.argv)")
        rendered_src = renderer.render_operation_command(config.OperationCode.LOAD_MODULE, source_b64, "--verbose", "42")
        assert rendered_src == "execute_source('import sys; print(sys.argv)', argv=['<remote>', '--verbose', '42'])"

        binary_b64 = util.convert_to_base64(b"\x7fELF\x00\xff")
        rendered_bin = renderer.render_operation_command(config.OperationCode.EXEC_FILE, binary_b64, "--opt", "val")
        assert rendered_bin == f"execute_binary(store_file(decode_base64({binary_b64!r})), '--opt', 'val', cleanup=True)"
