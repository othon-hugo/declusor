"""Real loopback E2E matrix verifying core.Application across discovered implants and transports."""

import dataclasses
import shlex
import subprocess
import sys
import time
from pathlib import Path

import pytest

from declusor import config, contract, core, presentation, testing


class _SpawningLauncherRenderer(core.LauncherRenderer):
    """LauncherRenderer subclass that executes rendered launchers locally over loopback."""

    def __init__(self, view: contract.IView) -> None:
        """Initialize renderer tracking all spawned target processes."""

        super().__init__(view)
        self.processes: list[subprocess.Popen[bytes]] = []

    def render(self, delivery: contract.LauncherDelivery, /) -> None:
        """Render launcher and spawn it as a local subprocess for loopback integration testing."""

        cmd = shlex.split(delivery.wrapped_text)
        if cmd and cmd[0] in ("python", "python3"):
            cmd[0] = sys.executable

        proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.processes.append(proc)
        super().render(delivery)

    def cleanup(self, timeout: float = 5.0) -> None:
        """Terminate and reap all spawned client subprocesses within a shared monotonic deadline."""

        deadline = time.monotonic() + timeout

        try:
            for proc in self.processes:
                if proc.poll() is None:
                    proc.kill()

            for proc in self.processes:
                remaining = max(0.1, deadline - time.monotonic())
                try:
                    proc.wait(timeout=remaining)
                except subprocess.TimeoutExpired:
                    continue
        finally:
            self.processes.clear()


class TestMxNMatrixIntegrationE2E:
    """End-to-end M x N matrix exercising Application.run() over real ephemeral loopback TCP sockets."""

    @pytest.mark.parametrize(
        ("implant_name", "transport_name", "launcher_kind", "extra_args"),
        [
            ("py_socket", "tcp", config.LauncherKind.STAGELESS, ()),
            ("py_socket", "tcp", config.LauncherKind.STAGED, ()),
            ("py_socket", "xor", config.LauncherKind.STAGELESS, ("--transport-key", "mxn-xor-secret")),
            ("py_socket", "xor", config.LauncherKind.STAGELESS, ()),
            ("py_socket", "hmac", config.LauncherKind.STAGELESS, ("--transport-key", "mxn-hmac-secret")),
            ("py_socket", "hmac", config.LauncherKind.STAGELESS, ()),
            ("shell_socket", "tcp", config.LauncherKind.STAGELESS, ()),
            ("shell_socket", "tcp", config.LauncherKind.STAGED, ()),
        ],
    )
    def test_application_run__compatible_mxn_matrix__executes_session_commands_over_loopback(
        self,
        tmp_path: Path,
        implant_name: str,
        transport_name: str,
        launcher_kind: config.LauncherKind,
        extra_args: tuple[str, ...],
    ) -> None:
        """Application binds port 0, spawns client, completes handshake, and runs command/eval/download/info/exit."""

        src_file = tmp_path / "source_payload.bin"
        dst_file = tmp_path / "downloaded_payload.bin"
        src_bytes = b"mxn-download-header\n\x00\x01\x02\xfe\xfftail\n"
        src_file.write_bytes(src_bytes)

        marker = f"mxn_ok_{implant_name}_{transport_name}_{launcher_kind.value}"
        commands: list[str] = [f'command "echo {marker}"']
        if implant_name == "py_socket":
            commands.append("eval \"print('mxn_eval_ok')\"")
        commands.extend(
            [
                f"download {shlex.quote(str(src_file))} {shlex.quote(str(dst_file))}",
                "info",
                "exit",
            ]
        )

        implant_manager = core.ImplantManager().discover()
        transport_manager = core.TransportManager().discover()
        parser = core.DeclusorParser("declusor")
        session_cfg = parser.parse(
            implant_manager,
            transport_manager,
            [
                "127.0.0.1",
                "0",
                "-i",
                implant_name,
                "-t",
                transport_name,
                "-K",
                launcher_kind.value,
                "--timeout",
                "5.0",
                *extra_args,
            ],
        )

        router = core.Router()
        view = testing.DummyView()
        input_source = testing.DummyInputSource(commands)
        launcher_renderer = _SpawningLauncherRenderer(view)
        session_runner = presentation.PromptLoop("declusor_mxn")

        app = core.Application(
            router,
            view,
            implant_manager=implant_manager,
            transport_manager=transport_manager,
            launcher_renderer=launcher_renderer,
            session_runner=session_runner,
            input_source=input_source,
        )

        try:
            app.run(session_cfg)
        finally:
            launcher_renderer.cleanup()

        combined_output = b"".join(view.binary_data)
        assert marker.encode("utf-8") in combined_output, f"Missing marker {marker!r} in output: {combined_output!r}"

        if implant_name == "py_socket":
            assert b"mxn_eval_ok" in combined_output, f"Missing eval marker in output: {combined_output!r}"

        assert dst_file.exists(), "Downloaded file was not created."
        assert dst_file.read_bytes() == src_bytes

        info_text = "\n".join(view.messages)
        assert implant_name in info_text, f"Implant name {implant_name!r} missing from info output: {info_text!r}"
        assert transport_name in info_text, f"Transport name {transport_name!r} missing from info output: {info_text!r}"
        assert "16 (" in info_text, f"Expected 16 relocated bundled modules in info output: {info_text!r}"

        assert not view.errors, f"Unexpected session errors: {view.errors}"

    @pytest.mark.parametrize(
        ("implant_name", "transport_name", "launcher_kind"),
        [
            ("py_socket", "hmac", config.LauncherKind.STAGED),
            ("py_socket", "xor", config.LauncherKind.STAGED),
            ("shell_socket", "xor", config.LauncherKind.STAGELESS),
            ("shell_socket", "hmac", config.LauncherKind.STAGELESS),
        ],
    )
    def test_application_run__incompatible_mxn_combinations__raises_before_spawning(
        self,
        implant_name: str,
        transport_name: str,
        launcher_kind: config.LauncherKind,
    ) -> None:
        """Application rejects incompatible implant/transport/launcher compositions before binding or spawning."""

        implant_manager = core.ImplantManager().discover()
        transport_manager = core.TransportManager().discover()
        implant_cls = implant_manager.get(implant_name)
        transport_cls = transport_manager.get(transport_name)

        implant_cfg = dataclasses.replace(
            implant_cls.build_config("127.0.0.1", 0, implant_cls.extract_options({})),
            launcher_kind=launcher_kind,
        )
        transport_cfg = transport_cls.build_config("127.0.0.1", 0, transport_cls.extract_options({}))
        session_cfg = contract.SessionConfig(implant=implant_cfg, transport=transport_cfg)

        view = testing.DummyView()
        launcher_renderer = _SpawningLauncherRenderer(view)
        app = core.Application(
            core.Router(),
            view,
            implant_manager=implant_manager,
            transport_manager=transport_manager,
            launcher_renderer=launcher_renderer,
            session_runner=presentation.PromptLoop("declusor_mxn"),
            input_source=testing.DummyInputSource(["exit"]),
        )

        try:
            with pytest.raises(config.IncompatibleSessionError):
                app.run(session_cfg)
        finally:
            launcher_renderer.cleanup()

        assert not launcher_renderer.processes

    def test_application_run__wildcard_connect_host_and_multi_session_reuse__succeeds(self) -> None:
        """One Application instance reuses cleanly across wildcard-bound py_socket/hmac and shell_socket/tcp sessions."""

        implant_manager = core.ImplantManager().discover()
        transport_manager = core.TransportManager().discover()
        parser = core.DeclusorParser("declusor")
        view = testing.DummyView()
        launcher_renderer = _SpawningLauncherRenderer(view)
        session_runner = presentation.PromptLoop("declusor_reuse")
        input_source = testing.DummyInputSource([])

        app = core.Application(
            core.Router(),
            view,
            implant_manager=implant_manager,
            transport_manager=transport_manager,
            launcher_renderer=launcher_renderer,
            session_runner=session_runner,
            input_source=input_source,
        )

        sessions = (
            (
                ["0.0.0.0", "0", "--connect-host", "127.0.0.1", "-i", "py_socket", "-t", "hmac", "--timeout", "5.0"],
                'command "echo reuse_py_hmac_ok"',
                b"reuse_py_hmac_ok",
            ),
            (
                ["0.0.0.0", "0", "--connect-host", "127.0.0.1", "-i", "shell_socket", "-t", "tcp", "--timeout", "5.0"],
                'command "echo reuse_sh_tcp_ok"',
                b"reuse_sh_tcp_ok",
            ),
        )

        for cli_args, command_line, expected_marker in sessions:
            view.reset()
            input_source.feed_inputs(command_line, "exit")
            session_cfg = parser.parse(implant_manager, transport_manager, cli_args)

            try:
                app.run(session_cfg)
            finally:
                launcher_renderer.cleanup()

            combined = b"".join(view.binary_data)
            assert expected_marker in combined, f"Missing marker {expected_marker!r} in output: {combined!r}"
            assert not view.errors, f"Unexpected session errors: {view.errors}"
