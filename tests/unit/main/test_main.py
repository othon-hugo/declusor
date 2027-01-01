"""Unit tests for the run composition root and CLI entry point in declusor.main.main."""

import dataclasses
import io
import sys

import pytest

from declusor import config, contract, core, main, testing


def _build_in_memory_dependencies(
    *,
    run_error: BaseException | None = None,
) -> tuple[
    main.RuntimeDependencies,
    testing.DummySessionRunner,
    testing.DummyView,
    testing.DummyInputSource,
    testing.DummyConnection,
]:
    """Build deterministic in-memory RuntimeDependencies for main.run()."""

    testing.DummyImplant.reset()
    testing.DummyTransportExtension.reset()
    dummy_conn = testing.DummyConnection()
    dummy_runtime = testing.DummyImplantRuntime(connection_to_return=dummy_conn)
    testing.DummyImplant.runtime_instance = dummy_runtime

    implant_manager = core.ImplantManager()
    implant_manager.register(testing.DummyImplant)

    transport_manager = core.TransportManager()
    transport_manager.register(testing.DummyTransportExtension)

    view = testing.DummyView()
    runner = testing.DummySessionRunner(run_error=run_error)
    input_source = testing.DummyInputSource()
    router = core.Router()
    renderer = core.LauncherRenderer(view)
    listener = testing.MemoryTransportListener()
    _ = listener.create_client()

    deps = main.RuntimeDependencies(
        implant_manager=implant_manager,
        transport_manager=transport_manager,
        transport_listener=listener,
        launcher_renderer=renderer,
        router=router,
        view=view,
        input_source=input_source,
        session_runner=runner,
    )

    return deps, runner, view, input_source, dummy_conn


class TestRuntimeDependencies:
    """Tests verifying RuntimeDependencies immutability and defaults."""

    def test_runtime_dependencies__defaults__are_all_none(self) -> None:
        """RuntimeDependencies defaults all optional overrides to None."""

        deps = main.RuntimeDependencies()

        assert deps.implant_manager is None
        assert deps.transport_manager is None
        assert deps.transport_listener is None
        assert deps.launcher_renderer is None
        assert deps.router is None
        assert deps.view is None
        assert deps.input_source is None
        assert deps.session_runner is None

    def test_runtime_dependencies__mutation__raises_frozen_instance_error(self) -> None:
        """RuntimeDependencies is frozen and rejects post-construction mutation."""

        deps = main.RuntimeDependencies()

        with pytest.raises(dataclasses.FrozenInstanceError):
            deps.router = core.Router()  # type: ignore[misc]


class TestRunDispatch:
    """Tests verifying CLI argument handling and dispatching in run()."""

    def test_main__with_explicit_argv__parses_and_executes_application(self) -> None:
        """main parses explicit argv sequence and executes terminal application returning 0."""

        deps, runner, _, _, dummy_conn = _build_in_memory_dependencies()

        exit_code = main.run(["127.0.0.1", "9000"], dependencies=deps)

        assert exit_code == config.ExitCode.SUCCESS
        assert len(runner.run_calls) == 1
        assert runner.run_calls[0][0].connection is dummy_conn

    def test_main__with_argv_none__reads_arguments_from_sys_argv(self) -> None:
        """main falls back to sys.argv[1:] when argv is omitted or None."""

        deps, runner, _, _, _ = _build_in_memory_dependencies()
        original_argv = list(sys.argv)

        try:
            sys.argv = ["declusor", "10.0.0.1", "8888"]
            exit_code = main.run(None, dependencies=deps)
        finally:
            sys.argv = original_argv

        assert exit_code == config.ExitCode.SUCCESS
        assert len(runner.run_calls) == 1

    def test_main__with_argv_tuple__converts_to_list_and_executes(self) -> None:
        """main accepts non-list sequence for argv and executes application successfully."""

        deps, runner, _, _, _ = _build_in_memory_dependencies()

        exit_code = main.run(("127.0.0.1", "9000"), dependencies=deps)

        assert exit_code == config.ExitCode.SUCCESS
        assert len(runner.run_calls) == 1

    def test_main__with_comprehensive_cli_options__executes_cleanly(self) -> None:
        """main parses timeout, implant, transport, and launcher-output flags without error."""

        deps, runner, _, _, _ = _build_in_memory_dependencies()

        exit_code = main.run(
            [
                "127.0.0.1",
                "9000",
                "-i",
                testing.DummyImplant.name,
                "-t",
                testing.DummyTransportExtension.name,
                "-m",
                "cli",
                "-T",
                "12.5",
                "--launcher-output",
                "silent",
            ],
            dependencies=deps,
        )

        assert exit_code == config.ExitCode.SUCCESS
        assert len(runner.run_calls) == 1

    def test_main_keyword_only__rejects_positional_dependencies(self) -> None:
        """main rejects dependencies passed as a positional argument."""

        deps = main.RuntimeDependencies()

        with pytest.raises(TypeError):
            main.run(["127.0.0.1", "9000"], deps)  # type: ignore[misc]


class TestRunExecutionModes:
    """Tests verifying execution mode dispatching and unsupported mode rejection in run()."""

    def test_main__when_mode_is_cli__runs_terminal_app_and_returns_zero(self) -> None:
        """main executes terminal application when mode is CLI and returns 0."""

        deps, runner, _, _, _ = _build_in_memory_dependencies()

        exit_code = main.run(["127.0.0.1", "9000", "--mode", "cli"], dependencies=deps)

        assert exit_code == config.ExitCode.SUCCESS
        assert len(runner.run_calls) == 1

    def test_main__when_mode_is_unsupported_with_custom_stderr__writes_diagnostic_to_custom_stream(self) -> None:
        """main directs unsupported mode diagnostic output to injected stderr stream."""

        custom_err = io.StringIO()
        exit_code = main.run(["127.0.0.1", "9000", "--mode", "unsupported"], stderr=custom_err)

        assert exit_code != config.ExitCode.SUCCESS
        assert "invalid ExecutionMode value" in custom_err.getvalue()


class TestRunExceptionHandling:
    """Tests verifying domain exception and interrupt exit code mappings in run()."""

    def test_main__when_parser_error_invalid_option__prints_parser_error_and_returns_two(
        self,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """main catches ParserError from unrecognized flags, prints diagnostic, and returns 2."""

        deps, _, _, _, _ = _build_in_memory_dependencies()
        exit_code = main.run(["--bad-option"], dependencies=deps)

        assert exit_code == config.ExitCode.USAGE_ERROR
        captured = capsys.readouterr()
        assert "parser error:" in captured.err

    def test_main__when_parser_error_empty_argv__prints_parser_error_and_returns_two(
        self,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """main catches ParserError from missing required arguments and returns 2."""

        exit_code = main.run([])

        assert exit_code == config.ExitCode.USAGE_ERROR
        captured = capsys.readouterr()
        assert "parser error:" in captured.err

    def test_main__when_parser_error_invalid_port__prints_parser_error_and_returns_two(
        self,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """main catches ParserError from out-of-range port numbers and returns 2."""

        exit_code = main.run(["127.0.0.1", "70000"])

        assert exit_code == config.ExitCode.USAGE_ERROR
        captured = capsys.readouterr()
        assert "parser error:" in captured.err

    def test_main__when_parser_error_with_custom_stderr__writes_to_custom_stream_and_returns_two(self) -> None:
        """main writes parser errors to custom stderr stream when provided."""

        custom_err = io.StringIO()
        exit_code = main.run(["--invalid-argument"], stderr=custom_err)

        assert exit_code == config.ExitCode.USAGE_ERROR
        assert "parser error:" in custom_err.getvalue()
        assert "hint: run 'declusor --help' for usage." in custom_err.getvalue()

    def test_main__when_connection_error_raised__prints_declusor_error_and_returns_one(
        self,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """main catches ConnectionError, prints declusor error to stderr, and returns 1."""

        deps, _, _, _, _ = _build_in_memory_dependencies(run_error=config.ConnectionError("connection failed"))
        exit_code = main.run(["127.0.0.1", "9000"], dependencies=deps)

        assert exit_code == config.ExitCode.FAILURE
        captured = capsys.readouterr()
        assert "declusor error: connection failed" in captured.err

    def test_main__when_invalid_operation_raised__prints_declusor_error_and_returns_one(
        self,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """main catches InvalidOperation, prints declusor error, and returns 1."""

        deps, _, _, _, _ = _build_in_memory_dependencies(run_error=config.InvalidOperation("operation rejected"))
        exit_code = main.run(["127.0.0.1", "9000"], dependencies=deps)

        assert exit_code == config.ExitCode.FAILURE
        captured = capsys.readouterr()
        assert "declusor error: invalid operation: operation rejected" in captured.err

    def test_main__when_router_error_raised__prints_declusor_error_and_returns_one(
        self,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """main catches RouterError, prints declusor error, and returns 1."""

        deps, _, _, _, _ = _build_in_memory_dependencies(run_error=config.RouterError("unknown command"))
        exit_code = main.run(["127.0.0.1", "9000"], dependencies=deps)

        assert exit_code == config.ExitCode.FAILURE
        captured = capsys.readouterr()
        assert "declusor error: invalid route: 'unknown command'" in captured.err

    def test_main__when_storage_error_raised__prints_declusor_error_and_returns_one(
        self,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """main catches StorageError, prints declusor error, and returns 1."""

        deps, _, _, _, _ = _build_in_memory_dependencies(run_error=config.StorageError("disk read failure"))
        exit_code = main.run(["127.0.0.1", "9000"], dependencies=deps)

        assert exit_code == config.ExitCode.FAILURE
        captured = capsys.readouterr()
        assert "declusor error: disk read failure" in captured.err

    def test_main__when_declusor_error_with_custom_stderr__writes_to_custom_stream_and_returns_one(self) -> None:
        """main writes DeclusorException diagnostics to custom stderr stream when provided."""

        custom_err = io.StringIO()
        deps, _, _, _, _ = _build_in_memory_dependencies(run_error=config.ConnectionError("custom error message"))
        exit_code = main.run(["127.0.0.1", "9000"], dependencies=deps, stderr=custom_err)

        assert exit_code == config.ExitCode.FAILURE
        assert "declusor error: custom error message" in custom_err.getvalue()

    def test_main__when_keyboard_interrupt_raised__returns_zero_silently(
        self,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """main catches KeyboardInterrupt and returns 0 without writing errors."""

        deps, _, _, _, _ = _build_in_memory_dependencies(run_error=KeyboardInterrupt())
        exit_code = main.run(["127.0.0.1", "9000"], dependencies=deps)

        assert exit_code == config.ExitCode.SUCCESS
        captured = capsys.readouterr()
        assert captured.err == ""
        assert captured.out == ""

    def test_main__when_system_exit_zero_raised__returns_zero_silently(self) -> None:
        """main catches SystemExit(0) and returns 0 exit code."""

        deps, _, _, _, _ = _build_in_memory_dependencies(run_error=SystemExit(0))
        exit_code = main.run(["127.0.0.1", "9000"], dependencies=deps)

        assert exit_code == config.ExitCode.SUCCESS

    def test_main__when_system_exit_arbitrary_int_or_message__maps_cleanly_without_numeric_stderr_leak(self) -> None:
        """Arbitrary numeric SystemExit maps to FAILURE silently while string messages print to stderr."""

        int_err = io.StringIO()
        deps_int, _, _, _, _ = _build_in_memory_dependencies(run_error=SystemExit(130))
        code_int = main.run(["127.0.0.1", "9000"], dependencies=deps_int, stderr=int_err)

        assert code_int == config.ExitCode.FAILURE
        assert int_err.getvalue() == ""

        msg_err = io.StringIO()
        deps_msg, _, _, _, _ = _build_in_memory_dependencies(run_error=SystemExit("fatal abort"))
        code_msg = main.run(["127.0.0.1", "9000"], dependencies=deps_msg, stderr=msg_err)

        assert code_msg == config.ExitCode.FAILURE
        assert msg_err.getvalue() == "fatal abort\n"


class TestRunAgentOrchestration:
    """Tests verifying programmatic agent orchestration and in-memory execution via run()."""

    def test_main__full_headless_orchestration_with_doubles__executes_cleanly_and_returns_zero(self) -> None:
        """main orchestrates full in-memory headless execution using injected test doubles."""

        deps, runner, view, input_source, dummy_conn = _build_in_memory_dependencies()
        err_stream = io.StringIO()

        exit_code = main.run(
            ["127.0.0.1", "9000", "-i", testing.DummyImplant.name, "-t", testing.DummyTransportExtension.name],
            dependencies=deps,
            stderr=err_stream,
        )

        assert exit_code == config.ExitCode.SUCCESS
        assert err_stream.getvalue() == ""
        assert len(runner.run_calls) == 1
        session, _ = runner.run_calls[0]
        assert session.connection is dummy_conn
        assert session.view is view
        assert session.input is input_source

    def test_main__custom_stderr_redirection__leaves_sys_stderr_unpolluted(
        self,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """Passing custom stderr stream keeps sys.stderr clean when errors occur."""

        custom_err = io.StringIO()
        deps, _, _, _, _ = _build_in_memory_dependencies(run_error=config.ConnectionError("isolated socket failure"))

        exit_code = main.run(
            ["127.0.0.1", "9000"],
            dependencies=deps,
            stderr=custom_err,
        )

        assert exit_code == config.ExitCode.FAILURE
        assert "declusor error: isolated socket failure" in custom_err.getvalue()

        captured = capsys.readouterr()
        assert captured.err == ""

    def test_main__sigterm_handler__restored_after_run_and_cleans_up_on_delivery(self) -> None:
        """SIGTERM handler is installed during main.run, unwinds resources cleanly, and is restored afterward."""

        import os
        import signal

        original_handler = signal.getsignal(signal.SIGTERM)
        observed_handler_in_run: list[object] = []

        class _SigtermRunner(testing.DummySessionRunner):
            def run(self, session: contract.SessionContext, router: contract.IRouter) -> None:
                observed_handler_in_run.append(signal.getsignal(signal.SIGTERM))
                os.kill(os.getpid(), signal.SIGTERM)

        deps, _, _, _, dummy_conn = _build_in_memory_dependencies()
        sigterm_deps = dataclasses.replace(deps, session_runner=_SigtermRunner())

        exit_code = main.run(["127.0.0.1", "9000"], dependencies=sigterm_deps)

        assert exit_code == config.ExitCode.SUCCESS
        assert observed_handler_in_run and observed_handler_in_run[0] is not original_handler
        assert signal.getsignal(signal.SIGTERM) is original_handler
        assert dummy_conn.is_closed is True

    def test_main__invoked_from_worker_thread__skips_sigterm_registration_without_error(self) -> None:
        """Running main.run on a non-main thread skips signal registration safely."""

        import threading

        deps, _, _, _, _ = _build_in_memory_dependencies()
        results: list[config.ExitCode] = []
        errors: list[BaseException] = []

        def _worker() -> None:
            try:
                results.append(main.run(["127.0.0.1", "9000"], dependencies=deps))
            except BaseException as exc:
                errors.append(exc)

        thread = threading.Thread(target=_worker)
        thread.start()
        thread.join(timeout=5.0)

        assert not thread.is_alive()
        assert errors == []
        assert results == [config.ExitCode.SUCCESS]

    def test_main__session_runner_reports_failure_exit_code__propagates_exit_code_one(self) -> None:
        """main.run propagates ExitCode.FAILURE when session_runner ends with failure."""

        class _FailingExitCodeRunner(testing.DummySessionRunner):
            @property
            def exit_code(self) -> config.ExitCode:
                return config.ExitCode.FAILURE

        deps, _, _, _, _ = _build_in_memory_dependencies()
        failing_deps = dataclasses.replace(deps, session_runner=_FailingExitCodeRunner())

        exit_code = main.run(["127.0.0.1", "9000"], dependencies=failing_deps)

        assert exit_code == config.ExitCode.FAILURE
