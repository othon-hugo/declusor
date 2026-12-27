"""Unit tests for TerminalView presentation component in declusor.presentation.view."""

import io
import sys
from typing import BinaryIO

import pytest

from declusor import config, contract, presentation


class FlushTrackingTextIO(io.StringIO):
    """In-memory text stream recording the number of explicit flush invocations."""

    def __init__(self, initial_value: str = "") -> None:
        """Initialize text stream with flush counter."""

        super().__init__(initial_value)
        self.flush_count: int = 0

    def flush(self) -> None:
        """Increment flush counter and flush underlying text buffer."""

        self.flush_count += 1
        super().flush()


class FlushTrackingBinaryIO(io.BytesIO):
    """In-memory binary stream recording the number of explicit flush invocations."""

    def __init__(self, initial_bytes: bytes = b"") -> None:
        """Initialize binary stream with flush counter."""

        super().__init__(initial_bytes)
        self.flush_count: int = 0

    def flush(self) -> None:
        """Increment flush counter and flush underlying binary buffer."""

        self.flush_count += 1
        super().flush()


class CustomStreamWithBuffer(io.StringIO):
    """Text stream possessing a dedicated underlying binary buffer attribute."""

    def __init__(self) -> None:
        """Initialize text stream with a dedicated BytesIO buffer."""

        super().__init__()
        self.buffer: BinaryIO = io.BytesIO()


class TestTerminalViewInitialization:
    """Tests verifying TerminalView stream binding and contract conformance."""

    def test_terminal_view_contract_conformance__implements_iview(self) -> None:
        """TerminalView satisfies the IView contract interface."""

        view = presentation.TerminalView()

        assert isinstance(view, contract.IView)

    def test_terminal_view_default_initialization__binds_to_system_streams(self) -> None:
        """TerminalView defaults stdout, stderr, and binary buffer to standard sys streams."""

        view = presentation.TerminalView()

        assert view._stdout is sys.stdout
        assert view._stderr is sys.stderr
        assert view._buffer is sys.stdout.buffer

    def test_terminal_view_injected_streams__binds_custom_streams(self) -> None:
        """TerminalView retains injected custom text and binary streams."""

        stdout = io.StringIO()
        stderr = io.StringIO()
        buffer = io.BytesIO()

        view = presentation.TerminalView(stdout=stdout, stderr=stderr, buffer=buffer)

        assert view._stdout is stdout
        assert view._stderr is stderr
        assert view._buffer is buffer

    def test_terminal_view_injected_buffer__binds_custom_binary_buffer(self) -> None:
        """TerminalView binds the injected binary buffer directly."""

        custom_buf = io.BytesIO()
        view = presentation.TerminalView(buffer=custom_buf)

        assert view._buffer is custom_buf


class TestTerminalViewTextOutputs:
    """Tests verifying standard text output methods and formatting on TerminalView."""

    def test_terminal_view_write_message__writes_message_with_newline_to_stdout_and_flushes(self) -> None:
        """write_message writes message content followed by newline to stdout and flushes."""

        stdout = FlushTrackingTextIO()
        view = presentation.TerminalView(stdout=stdout)

        view.write_message("status report")

        assert stdout.getvalue() == "status report\n"
        assert stdout.flush_count == 1

    def test_terminal_view_write_message_empty_string__writes_only_newline(self) -> None:
        """write_message with an empty string writes only a single newline character."""

        stdout = FlushTrackingTextIO()
        view = presentation.TerminalView(stdout=stdout)

        view.write_message("")

        assert stdout.getvalue() == "\n"
        assert stdout.flush_count == 1

    def test_terminal_view_write_info__writes_with_info_prefix_and_newline_to_stdout_and_flushes(self) -> None:
        """write_info prefixes message with 'info: ' and flushes stdout."""

        stdout = FlushTrackingTextIO()
        view = presentation.TerminalView(stdout=stdout)

        view.write_info("system ready")

        assert stdout.getvalue() == "info: system ready\n"
        assert stdout.flush_count == 1

    def test_terminal_view_write_success__writes_with_success_prefix_and_newline_to_stdout_and_flushes(self) -> None:
        """write_success prefixes message with 'success: ' and flushes stdout."""

        stdout = FlushTrackingTextIO()
        view = presentation.TerminalView(stdout=stdout)

        view.write_success("transaction confirmed")

        assert stdout.getvalue() == "success: transaction confirmed\n"
        assert stdout.flush_count == 1

    def test_terminal_view_write_message_multiline__writes_all_lines_to_stdout_and_flushes(self) -> None:
        """write_message writes multiline message preserving line breaks and flushes."""

        stdout = FlushTrackingTextIO()
        view = presentation.TerminalView(stdout=stdout)

        view.write_message("first line\nsecond line\nthird line")

        assert stdout.getvalue() == "first line\nsecond line\nthird line\n"
        assert stdout.flush_count == 1

    def test_terminal_view_write_info_multiline__writes_prefixed_multiline_to_stdout_and_flushes(self) -> None:
        """write_info prefixes multiline text with 'info: ' and flushes."""

        stdout = FlushTrackingTextIO()
        view = presentation.TerminalView(stdout=stdout)

        view.write_info("step 1\nstep 2")

        assert stdout.getvalue() == "info: step 1\nstep 2\n"
        assert stdout.flush_count == 1

    def test_terminal_view_write_success_multiline__writes_prefixed_multiline_to_stdout_and_flushes(self) -> None:
        """write_success prefixes multiline text with 'success: ' and flushes."""

        stdout = FlushTrackingTextIO()
        view = presentation.TerminalView(stdout=stdout)

        view.write_success("task done\ncleanup completed")

        assert stdout.getvalue() == "success: task done\ncleanup completed\n"
        assert stdout.flush_count == 1


class TestTerminalViewErrorAndWarningOutputs:
    """Tests verifying error and warning reporting to stderr on TerminalView."""

    def test_terminal_view_write_error_with_string__writes_with_error_prefix_to_stderr_and_flushes(self) -> None:
        """write_error with string prefixes message with 'error: ' on stderr and flushes."""

        stderr = FlushTrackingTextIO()
        view = presentation.TerminalView(stderr=stderr)

        view.write_error("unhandled fault")

        assert stderr.getvalue() == "error: unhandled fault\n"
        assert stderr.flush_count == 1

    def test_terminal_view_write_error_with_standard_exception__formats_exception_message(self) -> None:
        """write_error formats BaseException instances as 'error: <str(exception)>'."""

        stderr = FlushTrackingTextIO()
        view = presentation.TerminalView(stderr=stderr)

        view.write_error(ValueError("invalid dimension"))

        assert stderr.getvalue() == "error: invalid dimension\n"
        assert stderr.flush_count == 1

    def test_terminal_view_write_error_with_declusor_exception__formats_domain_exception(self) -> None:
        """write_error formats DeclusorException instances with their complete message."""

        stderr = FlushTrackingTextIO()
        view = presentation.TerminalView(stderr=stderr)

        view.write_error(config.CommandError("process aborted"))

        assert stderr.getvalue() == "error: command error: process aborted\n"
        assert stderr.flush_count == 1

    def test_terminal_view_write_warning_with_string__writes_with_warning_prefix_to_stderr_and_flushes(self) -> None:
        """write_warning with string prefixes message with 'warning: ' on stderr and flushes."""

        stderr = FlushTrackingTextIO()
        view = presentation.TerminalView(stderr=stderr)

        view.write_warning("resource low")

        assert stderr.getvalue() == "warning: resource low\n"
        assert stderr.flush_count == 1

    def test_terminal_view_write_warning_with_standard_exception__formats_exception_message(self) -> None:
        """write_warning formats BaseException instances as 'warning: <str(exception)>'."""

        stderr = FlushTrackingTextIO()
        view = presentation.TerminalView(stderr=stderr)

        view.write_warning(RuntimeError("transient degradation"))

        assert stderr.getvalue() == "warning: transient degradation\n"
        assert stderr.flush_count == 1

    def test_terminal_view_write_warning_with_declusor_warning__formats_domain_warning(self) -> None:
        """write_warning formats DeclusorWarning instances with warning prefix."""

        stderr = FlushTrackingTextIO()
        view = presentation.TerminalView(stderr=stderr)

        view.write_warning(config.DeclusorWarning("experimental feature active"))

        assert stderr.getvalue() == "warning: experimental feature active\n"
        assert stderr.flush_count == 1

    def test_terminal_view_write_error_multiline__writes_prefixed_multiline_to_stderr_and_flushes(self) -> None:
        """write_error prefixes multiline error text with 'error: ' on stderr and flushes."""

        stderr = FlushTrackingTextIO()
        view = presentation.TerminalView(stderr=stderr)

        view.write_error("traceback start\ninner frame\nfatal condition")

        assert stderr.getvalue() == "error: traceback start\ninner frame\nfatal condition\n"
        assert stderr.flush_count == 1

    def test_terminal_view_write_warning_multiline__writes_prefixed_multiline_to_stderr_and_flushes(self) -> None:
        """write_warning prefixes multiline warning text with 'warning: ' on stderr and flushes."""

        stderr = FlushTrackingTextIO()
        view = presentation.TerminalView(stderr=stderr)

        view.write_warning("deprecated API\nuse new signature")

        assert stderr.getvalue() == "warning: deprecated API\nuse new signature\n"
        assert stderr.flush_count == 1


class TestTerminalViewBinaryOutput:
    """Tests verifying raw binary streaming on TerminalView."""

    def test_terminal_view_write_binary_data__writes_verbatim_bytes_and_flushes(self) -> None:
        """write_binary_data writes exact byte payload to the binary buffer and flushes."""

        buffer = FlushTrackingBinaryIO()
        view = presentation.TerminalView(buffer=buffer)

        view.write_binary_data(b"\x00\x01\x02\xff")

        assert buffer.getvalue() == b"\x00\x01\x02\xff"
        assert buffer.flush_count == 1

    def test_terminal_view_write_binary_data_empty_bytes__flushes_without_error(self) -> None:
        """write_binary_data with empty byte payload executes cleanly and flushes."""

        buffer = FlushTrackingBinaryIO()
        view = presentation.TerminalView(buffer=buffer)

        view.write_binary_data(b"")

        assert buffer.getvalue() == b""
        assert buffer.flush_count == 1

    def test_terminal_view_write_binary_data_large_chunk__writes_entire_payload(self) -> None:
        """write_binary_data writes large binary chunks completely."""

        buffer = FlushTrackingBinaryIO()
        view = presentation.TerminalView(buffer=buffer)
        large_payload = b"A" * 65536

        view.write_binary_data(large_payload)

        assert buffer.getvalue() == large_payload
        assert buffer.flush_count == 1

    def test_terminal_view_clear__writes_ansi_clear_sequence_to_stdout_and_flushes(self) -> None:
        """clear writes ANSI clear-screen and cursor-home sequence to stdout and flushes."""

        stdout = FlushTrackingTextIO()
        view = presentation.TerminalView(stdout=stdout)

        view.clear()

        assert stdout.getvalue() == "\033[2J\033[H"
        assert stdout.flush_count == 1


class TestTerminalViewStreamIsolation:
    """Tests verifying channel separation between stdout, stderr, and binary buffer."""

    def test_terminal_view_stream_routing__keeps_stdout_and_stderr_strictly_separated(self) -> None:
        """Text written to stdout does not leak into stderr, and vice-versa."""

        stdout = io.StringIO()
        stderr = io.StringIO()
        buffer = io.BytesIO()
        view = presentation.TerminalView(stdout=stdout, stderr=stderr, buffer=buffer)

        view.write_message("stdout line")
        view.write_info("stdout info")
        view.write_success("stdout success")

        assert stderr.getvalue() == ""
        assert buffer.getvalue() == b""

        view.write_error("stderr error")
        view.write_warning("stderr warning")

        assert stdout.getvalue() == "stdout line\ninfo: stdout info\nsuccess: stdout success\n"
        assert stderr.getvalue() == "error: stderr error\nwarning: stderr warning\n"
        assert buffer.getvalue() == b""

    def test_terminal_view_capsys_integration__verifies_unconfigured_instance_outputs_to_pytest_capsys(
        self,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """Default TerminalView routes properly to standard process streams captured by capsys."""

        view = presentation.TerminalView()

        view.write_message("captured stdout")
        view.write_error("captured stderr")

        captured = capsys.readouterr()
        assert captured.out == "captured stdout\n"
        assert captured.err == "error: captured stderr\n"


class TestTerminalViewPositionalParameters:
    """Tests verifying positional-only parameter enforcement across TerminalView methods."""

    def test_terminal_view_write_message_keyword_call__raises_type_error(self) -> None:
        """write_message enforces positional-only argument passing for message."""

        view = presentation.TerminalView()

        with pytest.raises(TypeError, match="positional-only"):
            view.write_message(message="hello")  # type: ignore[call-arg]

    def test_terminal_view_write_error_keyword_call__raises_type_error(self) -> None:
        """write_error enforces positional-only argument passing for message."""

        view = presentation.TerminalView()

        with pytest.raises(TypeError, match="positional-only"):
            view.write_error(message="fatal")  # type: ignore[call-arg]

    def test_terminal_view_write_warning_keyword_call__raises_type_error(self) -> None:
        """write_warning enforces positional-only argument passing for message."""

        view = presentation.TerminalView()

        with pytest.raises(TypeError, match="positional-only"):
            view.write_warning(message="caution")  # type: ignore[call-arg]

    def test_terminal_view_write_info_keyword_call__raises_type_error(self) -> None:
        """write_info enforces positional-only argument passing for message."""

        view = presentation.TerminalView()

        with pytest.raises(TypeError, match="positional-only"):
            view.write_info(message="notice")  # type: ignore[call-arg]

    def test_terminal_view_write_success_keyword_call__raises_type_error(self) -> None:
        """write_success enforces positional-only argument passing for message."""

        view = presentation.TerminalView()

        with pytest.raises(TypeError, match="positional-only"):
            view.write_success(message="done")  # type: ignore[call-arg]


class TestTerminalViewAdapterAndConcurrency:
    """Tests for _TextStreamBinaryAdapter isolation and thread-safe concurrent writes."""

    def test_terminal_view_write_binary_data__custom_text_stdout__writes_via_adapter_without_buffer_leak(self) -> None:
        """When custom stdout is an io.StringIO without buffer, binary writes route into it safely."""

        stdout = io.StringIO()
        view = presentation.TerminalView(stdout=stdout)

        view.write_binary_data(b"hello binary")

        assert stdout.getvalue() == "hello binary"

    def test_terminal_view_concurrent_writes__thread_safe_under_task_lock(self) -> None:
        """Concurrent message writes serialize cleanly without losing lines."""

        import threading

        stdout = io.StringIO()
        view = presentation.TerminalView(stdout=stdout)
        workers: list[threading.Thread] = []

        for idx in range(10):

            def _write(worker_id: int = idx) -> None:
                for step in range(20):
                    view.write_message(f"w{worker_id}-{step}")

            thread = threading.Thread(target=_write)
            workers.append(thread)
            thread.start()

        for thread in workers:
            thread.join(timeout=5.0)

        lines = stdout.getvalue().splitlines()
        assert len(lines) == 200

    def test_terminal_view_write_binary_data_keyword_call__raises_type_error(self) -> None:
        """write_binary_data enforces positional-only argument passing for data."""

        view = presentation.TerminalView()

        with pytest.raises(TypeError, match="positional-only"):
            view.write_binary_data(data=b"chunk")  # type: ignore[call-arg]

    def test_terminal_view_ansi_colors__tty_enabled_and_disabled_by_no_color_or_dumb_term(
        self,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """TTY streams colorize status prefixes unless NO_COLOR or TERM=dumb is active."""

        class _TtyTextIO(io.StringIO):
            def isatty(self) -> bool:
                return True

        monkeypatch.delenv("NO_COLOR", raising=False)
        monkeypatch.setenv("TERM", "xterm-256color")

        out = _TtyTextIO()
        err = _TtyTextIO()
        view = presentation.TerminalView(stdout=out, stderr=err)

        view.write_info("ready")
        view.write_success("ok")
        view.write_warning("warn")
        view.write_error("fail")

        assert "\033[36minfo: \033[0mready\n" in out.getvalue()
        assert "\033[32msuccess: \033[0mok\n" in out.getvalue()
        assert "\033[33mwarning: \033[0mwarn\n" in err.getvalue()
        assert "\033[31merror: \033[0mfail\n" in err.getvalue()

        monkeypatch.setenv("NO_COLOR", "1")
        out_plain = _TtyTextIO()
        err_plain = _TtyTextIO()
        plain_view = presentation.TerminalView(stdout=out_plain, stderr=err_plain)
        plain_view.write_info("ready")
        plain_view.write_error("fail")
        assert out_plain.getvalue() == "info: ready\n"
        assert err_plain.getvalue() == "error: fail\n"

        monkeypatch.delenv("NO_COLOR", raising=False)
        monkeypatch.setenv("TERM", "dumb")
        out_dumb = _TtyTextIO()
        presentation.TerminalView(stdout=out_dumb).write_success("ok")
        assert out_dumb.getvalue() == "success: ok\n"
