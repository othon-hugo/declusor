"""Core E2E tests exercising the CLI entry point, argument parsing, plugin discovery, and exit codes."""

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
        assert "--plugin" in result.stdout
        assert "--transport-layer" in result.stdout
        assert "--transport-key" in result.stdout
        assert "--launcher-kind" in result.stdout
        assert "--launcher-output" in result.stdout

    def test_cli_invalid_port__subprocess__exits_with_usage_error(
        self,
        run_cli_subprocess: CliSubprocessRunner,
    ) -> None:
        """Supplying an out-of-range port exits with USAGE_ERROR (2)."""

        result = run_cli_subprocess(["127.0.0.1", "99999"])

        assert result.returncode == int(config.ExitCode.USAGE_ERROR)

    def test_cli_invalid_transport_layer__subprocess__exits_with_usage_error(
        self,
        run_cli_subprocess: CliSubprocessRunner,
    ) -> None:
        """Supplying an unrecognized transport layer exits with USAGE_ERROR (2)."""

        result = run_cli_subprocess(["127.0.0.1", "9000", "--transport-layer", "unknown"])

        assert result.returncode == int(config.ExitCode.USAGE_ERROR)

    def test_cli_unknown_plugin__subprocess__exits_with_usage_error(
        self,
        run_cli_subprocess: CliSubprocessRunner,
    ) -> None:
        """Selecting an unregistered plugin exits with USAGE_ERROR (2)."""

        result = run_cli_subprocess(["127.0.0.1", "9000", "--plugin", "does_not_exist"])

        assert result.returncode == int(config.ExitCode.USAGE_ERROR)


class TestCompositionRootE2E:
    """Full composition-root E2E tests via ``main.run(argv, dependencies=...)``."""

    def test_main_run__dropin_plugin_with_xor_and_custom_key__completes_full_lifecycle(
        self,
        tests_data_dir: Path,
    ) -> None:
        """CLI parsing, drop-in plugin discovery, transport wrapping, and REPL execution succeed end-to-end."""

        plugins_fixture_dir = tests_data_dir / "plugins"

        router = core.Router()
        view = testing.DummyView()
        input_source = testing.DummyInputSource(["command whoami", "exit"])
        session_runner = presentation.PromptLoop("declusor_e2e", router=router, session=None)
        _, server_tx = testing.create_memory_transport_pair()
        listener = testing.MemoryTransportListener(incoming_transports=[server_tx])

        dependencies = main.RuntimeDependencies(
            plugin_manager=core.PluginManager(),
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
                "--plugin-dir",
                str(plugins_fixture_dir),
                "--plugin",
                "synthetic_plugin",
                "--transport-layer",
                "xor",
                "--transport-key",
                "e2e-secret",
            ],
            dependencies=dependencies,
        )

        assert exit_code is config.ExitCode.SUCCESS
        assert listener.is_closed is True
        assert listener.accepted_count == 1
        assert view.binary_data == [b"chunk1\n", b"chunk2\n"]
        assert not view.errors
