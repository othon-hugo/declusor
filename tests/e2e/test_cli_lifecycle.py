"""Core E2E tests exercising the CLI entry point, argument parsing, extension discovery, and exit codes."""

from pathlib import Path

from declusor import config, core, main, presentation, testing

from .conftest import CliSubprocessRunner


class TestCliSubprocessE2E:
    """Black-box subprocess tests against ``python -m declusor``."""

    def test_cli_help__subprocess__exits_zero_and_lists_core_flags(
        self,
        run_cli_subprocess: CliSubprocessRunner,
    ) -> None:
        """Running ``python -m declusor --help`` exits 0 and documents core CLI options."""

        result = run_cli_subprocess(["--help"])

        assert result.returncode == int(config.ExitCode.SUCCESS)
        assert "--implant" in result.stdout
        assert "--implant-dir" in result.stdout
        assert "--transport" in result.stdout
        assert "--transport-dir" in result.stdout
        assert "--launcher-kind" in result.stdout
        assert "--launcher-output" in result.stdout

    def test_cli_contextual_transport_help__xor_transport__lists_transport_key_flag(
        self,
        run_cli_subprocess: CliSubprocessRunner,
    ) -> None:
        """Running ``python -m declusor -T xor --help`` displays XOR's dynamic --transport-key option."""

        result = run_cli_subprocess(["-T", "xor", "--help"])

        assert result.returncode == int(config.ExitCode.SUCCESS)
        assert "--transport-key" in result.stdout

    def test_cli_invalid_port__subprocess__exits_with_usage_error(
        self,
        run_cli_subprocess: CliSubprocessRunner,
    ) -> None:
        """Supplying an out-of-range port exits with USAGE_ERROR (2)."""

        result = run_cli_subprocess(["127.0.0.1", "99999"])

        assert result.returncode == int(config.ExitCode.USAGE_ERROR)

    def test_cli_invalid_transport__subprocess__exits_with_usage_error(
        self,
        run_cli_subprocess: CliSubprocessRunner,
    ) -> None:
        """Supplying an unrecognized transport exits with USAGE_ERROR (2)."""

        result = run_cli_subprocess(["127.0.0.1", "9000", "--transport", "unknown"])

        assert result.returncode == int(config.ExitCode.USAGE_ERROR)

    def test_cli_unknown_implant__subprocess__exits_with_usage_error(
        self,
        run_cli_subprocess: CliSubprocessRunner,
    ) -> None:
        """Selecting an unregistered implant exits with USAGE_ERROR (2)."""

        result = run_cli_subprocess(["127.0.0.1", "9000", "--implant", "does_not_exist"])

        assert result.returncode == int(config.ExitCode.USAGE_ERROR)

    def test_cli_incompatible_implant_and_transport__subprocess__exits_with_usage_error(
        self,
        run_cli_subprocess: CliSubprocessRunner,
    ) -> None:
        """Composing shell_socket (posix_sh) with xor (python-only) exits with USAGE_ERROR (2)."""

        result = run_cli_subprocess(["127.0.0.1", "9000", "--implant", "shell_socket", "--transport", "xor"])

        assert result.returncode == int(config.ExitCode.USAGE_ERROR)
        assert "does not support implant" in result.stderr


class TestCompositionRootE2E:
    """Full composition-root E2E tests via ``main.run(argv, dependencies=...)``."""

    def test_main_run__dropin_implant_and_dropin_transport__completes_full_lifecycle(
        self,
        tests_data_dir: Path,
    ) -> None:
        """CLI parsing, drop-in implant + transport discovery, dynamic options, and REPL succeed end-to-end."""

        implants_fixture_dir = tests_data_dir / "implants"
        transports_fixture_dir = tests_data_dir / "transports"

        router = core.Router()
        view = testing.DummyView()
        input_source = testing.DummyInputSource(["command whoami", "exit"])
        session_runner = presentation.PromptLoop("declusor_e2e", router=router, session=None)
        _, server_tx = testing.create_memory_transport_pair()
        listener = testing.MemoryTransportListener(incoming_transports=[server_tx])

        dependencies = main.RuntimeDependencies(
            implant_manager=core.ImplantManager(),
            transport_manager=core.TransportManager(),
            transport_listener=listener,
            launcher_renderer=core.LauncherRenderer(view),
            router=router,
            view=view,
            input_source=input_source,
            session_runner=session_runner,
        )

        exit_code = main.run(
            [
                "127.0.0.1",
                "9000",
                "--implant-dir",
                str(implants_fixture_dir),
                "--implant",
                "synthetic_implant",
                "--transport-dir",
                str(transports_fixture_dir),
                "--transport",
                "synthetic_transport",
                "--synthetic-token",
                "e2e-token",
            ],
            dependencies=dependencies,
        )

        assert exit_code is config.ExitCode.SUCCESS
        assert listener.is_closed is True
        assert listener.accepted_count == 1
        assert view.binary_data == [b"chunk1\n", b"chunk2\n"]
        assert not view.errors
