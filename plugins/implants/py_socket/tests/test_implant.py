"""Unit tests verifying PySocketImplant parser configuration, config builder, and runtime creation."""

import dataclasses
from pathlib import Path

import pytest
from declusor import config, contract, testing

import declusor_py_socket as py_socket


class TestPySocketImplantConfig:
    """Verify PySocketImplant configuration extraction, creation, and validation."""

    def test_build_config__default_assets__uses_bundled_assets(self) -> None:
        """When filesystem is None, implant builds default ImplantFilesystem from bundled assets."""

        options = py_socket.PySocketImplant.extract_options({})
        cfg = py_socket.PySocketImplant.build_config("127.0.0.1", 9000, options)

        assert cfg.kind == "py_socket"
        assert cfg.host == "127.0.0.1"
        assert cfg.port == 9000
        assert cfg.filesystem is not None
        py_socket.PySocketImplant.validate(cfg)

    def test_build_config__custom_filesystem__resolves_against_custom_filesystem(self, tmp_path: Path) -> None:
        """When custom filesystem is provided, implant resolves against that filesystem."""

        launchers = tmp_path / "launchers"
        launchers.mkdir()

        (launchers / "py_socket_client.py").write_text("#!/usr/bin/env python3", encoding="utf-8")
        (launchers / "py_socket_stager.py").write_text("import struct", encoding="utf-8")

        fs = contract.ImplantFilesystem.from_root(tmp_path)
        options = py_socket.PySocketImplant.extract_options({})
        cfg = py_socket.PySocketImplant.build_config("127.0.0.1", 9000, options, filesystem=fs)

        assert cfg.filesystem == fs
        py_socket.PySocketImplant.validate(cfg)

    def test_validate__missing_client_launcher_file__raises_parser_error(self, tmp_path: Path) -> None:
        """Verify implant configuration validation raises ParserError when client launcher file is missing."""

        fs = contract.ImplantFilesystem.from_root(tmp_path)
        options = py_socket.PySocketImplant.extract_options({})
        cfg = py_socket.PySocketImplant.build_config("127.0.0.1", 9000, options, filesystem=fs)

        with pytest.raises(config.ParserError, match="Client launcher file does not exist"):
            py_socket.PySocketImplant.validate(cfg)

    def test_validate__missing_stager_launcher_file_when_staged__raises_parser_error(self, tmp_path: Path) -> None:
        """Verify implant validation raises ParserError when stager file is missing for staged launcher."""

        launchers = tmp_path / "launchers"
        launchers.mkdir()
        (launchers / "py_socket_client.py").write_text("#!/usr/bin/env python3", encoding="utf-8")

        fs = contract.ImplantFilesystem.from_root(tmp_path)
        options = py_socket.PySocketImplant.extract_options({})
        cfg = dataclasses.replace(
            py_socket.PySocketImplant.build_config("127.0.0.1", 9000, options, filesystem=fs),
            launcher_kind=config.LauncherKind.STAGED,
        )

        with pytest.raises(config.ParserError, match="Stager launcher file does not exist"):
            py_socket.PySocketImplant.validate(cfg)


class TestPySocketImplantRuntime:
    """Verify PySocketImplant runtime creation and asset delivery."""

    def test_build_runtime__renders_bundled_staged_launcher_and_bootstraps_stage1_with_connector(self) -> None:
        """Verify Stage-0 stager is a transport-agnostic one-liner and Stage 1 embeds the connector."""

        options = py_socket.PySocketImplant.extract_options({})
        cfg = dataclasses.replace(
            py_socket.PySocketImplant.build_config("192.168.1.50", 5555, options),
            launcher_kind=config.LauncherKind.STAGED,
        )
        connector = "def _connect(sock=None):\n    return sock"
        runtime = py_socket.PySocketImplant.build_runtime(cfg, client_connector=connector)

        delivery = runtime.launcher
        assert isinstance(delivery, contract.LauncherDelivery)
        assert delivery.kind == config.LauncherKind.STAGED
        assert delivery.wrapper_template == py_socket.PySocketRuntime.STAGED_WRAPPER_TEMPLATE
        assert "\n" not in delivery.text
        assert "192.168.1.50" in delivery.text
        assert "5555" in delivery.text
        assert "def _connect" not in delivery.text
        assert "$DECLUSOR_TRANSPORT_CONNECTOR" not in delivery.text

        raw_transport = testing.DummyTransport(peer_address="192.168.1.50:5555")
        runtime.bootstrap_stage1(raw_transport)
        assert len(raw_transport.written_bytes) > 4
        stage1_source = raw_transport.written_bytes[4:].decode("utf-8")
        assert "def _connect(sock=None):" in stage1_source
        assert "$DECLUSOR_TRANSPORT_CONNECTOR" not in stage1_source

    def test_build_runtime__renders_bundled_stageless_launcher__substitutes_connection_parameters(self) -> None:
        """Verify stageless launcher renders with hex-encoded payload and injected connector."""

        options = py_socket.PySocketImplant.extract_options({})
        base_cfg = py_socket.PySocketImplant.build_config("192.168.1.50", 5555, options)
        cfg = dataclasses.replace(base_cfg, launcher_kind=config.LauncherKind.STAGELESS)
        connector = "def _connect():\n    return None"
        runtime = py_socket.PySocketImplant.build_runtime(cfg, client_connector=connector)

        delivery = runtime.launcher
        assert isinstance(delivery, contract.LauncherDelivery)
        assert delivery.kind == config.LauncherKind.STAGELESS
        assert delivery.wrapper_template == py_socket.PySocketRuntime.DEFAULT_WRAPPER_TEMPLATE
        assert "bytes.fromhex(" in delivery.wrapped_text
        assert delivery.text in delivery.wrapped_text

        decoded = bytes.fromhex(delivery.text).decode("utf-8")
        assert "def _connect():" in decoded
        assert "ACK = bytes.fromhex(" in decoded
        assert "$DECLUSOR_HOST" not in decoded
        assert "$DECLUSOR_PORT" not in decoded
        assert "$DECLUSOR_ACK" not in decoded
        assert "$DECLUSOR_TRANSPORT_CONNECTOR" not in decoded

    def test_build_runtime__creates_connection__returns_py_socket_connection_instance(self) -> None:
        """Verify runtime creates a valid py_socket.PySocketConnection instance."""

        options = py_socket.PySocketImplant.extract_options({})
        cfg = py_socket.PySocketImplant.build_config("127.0.0.1", 9000, options)
        dummy_trans = testing.DummyTransport(peer_address="127.0.0.1:9000")

        runtime = py_socket.PySocketImplant.build_runtime(cfg)
        client_connection = runtime.create_connection(dummy_trans)

        assert isinstance(client_connection, py_socket.PySocketConnection)
