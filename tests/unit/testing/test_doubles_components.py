"""Unit tests verifying DummyRouter, DummyApplication, and component doubles."""

import dataclasses
from pathlib import Path

import pytest

from declusor import config, contract, core, testing, util


class TestDummyImplantFileStore:
    """Verify behavior of the DummyImplantFileStore double."""

    def test_render_launcher_substitutions(self) -> None:
        """Ensure render_launcher substitutes host and port into script."""

        store = testing.DummyImplantFileStore()
        rendered = store.render_launcher("10.0.0.1", 4444)

        assert b"10.0.0.1" in rendered
        assert b"4444" in rendered
        assert len(store.render_calls) == 1

    def test_load_libraries(self) -> None:
        """Ensure load_all_libraries and load_library return payloads and record calls."""

        store = testing.DummyImplantFileStore()

        libraries = store.load_all_libraries()
        assert libraries == {"default.sh": b"dummy_library_payload"}
        assert store.load_all_libraries_calls == 1

        library = store.load_library("default.sh")
        assert library == b"dummy_library_payload"
        assert store.load_library_calls == ["default.sh"]

    def test_load_modules_and_overrides(self) -> None:
        """Ensure load_module supports default and custom module registrations."""

        store = testing.DummyImplantFileStore()

        assert store.load_module("default_mod") == b"module_bytes:default_mod"

        store.set_module("custom_mod", b"custom_content")
        assert store.load_module("custom_mod") == b"custom_content"
        assert store.load_module_calls == ["default_mod", "custom_mod"]

    def test_simulated_errors(self) -> None:
        """Ensure configured errors raise on library, module, or render operations."""

        store = testing.DummyImplantFileStore()

        store.load_library_error = config.ConnectionError("library load fail")
        with pytest.raises(config.ConnectionError, match="library load fail"):
            store.load_all_libraries()

        store.load_module_error = config.InvalidOperation("module load fail")
        with pytest.raises(config.InvalidOperation, match="module load fail"):
            store.load_module("bad_mod")

        store.render_error = config.InvalidOperation("render fail")
        with pytest.raises(config.InvalidOperation, match="render fail"):
            store.render_launcher("1.1.1.1", 1234)

    def test_find_module_modules_prefix_normalization(self) -> None:
        """Ensure find_module normalizes module names prefixed with modules/."""

        store = testing.DummyImplantFileStore(modules={"discovery/sysinfo": b"sysinfo"})

        resolved = store.find_module("modules/discovery/sysinfo")
        assert resolved is not None
        assert resolved.name == "sysinfo"

    def test_path_traversal__raises_storage_validation_error(self) -> None:
        """Ensure DummyImplantFileStore blocks path traversal across module and library lookups."""

        store = testing.DummyImplantFileStore()

        with pytest.raises(config.StorageValidationError, match="escapes"):
            store.find_module("../../etc/passwd")

        with pytest.raises(config.StorageValidationError, match="escapes"):
            store.find_library("../../etc/shadow")

        with pytest.raises(config.StorageValidationError, match="escapes"):
            store.load_module("../../etc/passwd")

        with pytest.raises(config.StorageValidationError, match="escapes"):
            store.load_library("/etc/passwd")

        with pytest.raises(config.StorageValidationError):
            store.find_module("")

        with pytest.raises(config.StorageValidationError):
            store.find_module(".")

        with pytest.raises(config.StorageValidationError):
            store.find_module("bad\x00name")

    def test_symlinked_filesystem__find_then_load_module__returns_registered_bytes(self, tmp_path: Path) -> None:
        """Module paths resolved through symlinked root directories still map to registered names."""

        real_root = tmp_path / "real_assets"
        real_root.mkdir()
        link_root = tmp_path / "link_assets"
        link_root.symlink_to(real_root)

        fs = contract.ImplantFilesystem(
            root=link_root,
            assets=link_root,
            launchers=link_root / "launchers",
            libraries=link_root / "libraries",
            modules=link_root / "modules",
        )
        store = testing.DummyImplantFileStore(
            modules={"discovery/sysinfo": b"symlinked_ok"},
            filesystem=fs,
        )

        mod_path = store.find_module("discovery/sysinfo")
        assert mod_path is not None
        assert store.load_module(mod_path) == b"symlinked_ok"


class TestDummyImplantRuntime:
    """Verify behavior of the DummyImplantRuntime double."""

    def test_launcher_delivery_properties(self) -> None:
        """Ensure launcher exposes text and script bytes matching client_script."""

        runtime = testing.DummyImplantRuntime(client_script="echo hello")

        assert isinstance(runtime.processor, contract.IImplantProcessor)
        assert isinstance(runtime.launcher, contract.LauncherDelivery)
        assert runtime.launcher.text == "echo hello"
        assert runtime.launcher.script == b"echo hello"

    def test_create_connection_tracking(self) -> None:
        """Ensure create_connection returns target connection and records instance."""

        conn = testing.DummyConnection()
        runtime = testing.DummyImplantRuntime(connection_to_return=conn)

        dummy_transport = testing.DummyTransport()
        created = runtime.create_connection(dummy_transport)

        assert created is conn
        assert runtime.created_connections == [conn]

    def test_client_connector_is_embedded_in_launcher_and_stage1(self) -> None:
        """Ensure DummyImplantRuntime embeds client_connector in default stageless launcher and stage1."""

        marker = "# CONFORMANCE_CONNECTOR_MARKER"
        stageless_rt = testing.DummyImplantRuntime(
            launcher_kind=config.LauncherKind.STAGELESS,
            client_connector=marker,
        )
        assert marker in stageless_rt.launcher.text

        staged_rt = testing.DummyImplantRuntime(
            launcher_kind=config.LauncherKind.STAGED,
            client_connector=marker,
        )
        raw_tx = testing.DummyTransport()
        staged_rt.bootstrap_stage1(raw_tx)
        assert marker.encode("utf-8") in raw_tx.written_bytes

    def test_dummy_implant_build_runtime__propagates_config_timeout_to_connection(self) -> None:
        """DummyImplant.build_runtime propagates ImplantConfig.timeout to created connections."""

        cfg = dataclasses.replace(
            testing.DummyImplant.build_config("127.0.0.1", 9000, testing.DummyImplantConfig()),
            timeout=2.75,
        )
        runtime = testing.DummyImplant.build_runtime(cfg)
        tx = testing.DummyTransport()
        conn = runtime.create_connection(tx)

        assert conn.timeout == 2.75
        assert tx.timeout == 2.75


class TestDummyImplant:
    """Verify behavior of the DummyImplant extension double."""

    def test_metadata_and_parser_configuration(self) -> None:
        """Ensure DummyImplant exposes metadata and records parser configuration."""

        testing.DummyImplant.reset()
        assert testing.DummyImplant.name == "dummy"

        parser = util.Parser()
        testing.DummyImplant.configure_parser(parser)
        assert testing.DummyImplant.configured_parsers == [parser]

    def test_options_extraction_and_config_building(self) -> None:
        """Ensure extract_options and build_config construct valid ImplantConfig."""

        raw = {"sample_key": "sample_val"}
        options = testing.DummyImplant.extract_options(raw)
        assert isinstance(options, dict)

        cfg = testing.DummyImplant.build_config("10.0.0.5", 8000, options)
        assert cfg.kind == "dummy"
        assert cfg.host == "10.0.0.5"
        assert cfg.port == 8000
        assert cfg.options == options

    def test_validation_and_simulated_errors(self) -> None:
        """Ensure validate enforces invariants and supports error injection."""

        testing.DummyImplant.reset()
        cfg = testing.DummyImplant.build_config("10.0.0.5", 8000, {})

        testing.DummyImplant.validate(cfg)

        testing.DummyImplant.validation_error = config.ParserError("invalid options")
        with pytest.raises(config.ParserError, match="invalid options"):
            testing.DummyImplant.validate(cfg)

    def test_build_runtime_and_reset(self) -> None:
        """Ensure build_runtime instantiates IImplantRuntime and reset() clears state."""

        testing.DummyImplant.reset()
        cfg = testing.DummyImplant.build_config("10.0.0.5", 8000, {})
        runtime = testing.DummyImplant.build_runtime(cfg)

        assert isinstance(runtime, contract.IImplantRuntime)

        parser = util.Parser()
        testing.DummyImplant.configure_parser(parser)
        assert len(testing.DummyImplant.configured_parsers) == 1

        testing.DummyImplant.reset()
        assert len(testing.DummyImplant.configured_parsers) == 0
        assert testing.DummyImplant.validation_error is None


class TestDummyRouter:
    """Verify behavior of the DummyRouter double."""

    def test_connect_and_locate_flow(self) -> None:
        """Ensure connect registers routes and locate dispatches controller."""

        router = testing.DummyRouter()

        def sample_handler(
            session: contract.SessionContext,
            req: contract.IControllerRequest[contract.ControllerArguments],
        ) -> contract.ControllerResult:
            """Sample documentation."""
            return contract.ControllerResult()

        router.connect("sample", contract.RouteRegistration(sample_handler))

        assert "sample" in router.routes
        assert router.locate("sample") is sample_handler
        assert router.locate_calls == ["sample"]
        assert router.help("sample") == contract.RouteHelp()

    def test_set_route_help_override(self) -> None:
        """Ensure set_route_help customizes the route help metadata."""

        router = testing.DummyRouter()

        def dummy_handler(
            session: contract.SessionContext,
            req: contract.IControllerRequest[contract.ControllerArguments],
        ) -> contract.ControllerResult:
            return contract.ControllerResult()

        router.connect("cmd", contract.RouteRegistration(dummy_handler))
        router.set_route_help("cmd", contract.RouteHelp("Short description.", "Additional details."))

        assert router.help("cmd") == contract.RouteHelp("Short description.", "Additional details.")

    def test_duplicate_route_error(self) -> None:
        """Ensure connecting an existing route raises DuplicateRouteError."""

        router = testing.DummyRouter()

        def handler(
            session: contract.SessionContext,
            req: contract.IControllerRequest[contract.ControllerArguments],
        ) -> contract.ControllerResult:
            return contract.ControllerResult()

        router.connect("dup", contract.RouteRegistration(handler))

        with pytest.raises(config.DuplicateRouteError, match="route already exists"):
            router.connect("dup", contract.RouteRegistration(handler))

    def test_unknown_route_error(self) -> None:
        """Ensure locating an unmapped route raises RouterError."""

        router = testing.DummyRouter()

        with pytest.raises(config.RouterError):
            router.locate("nonexistent_command")


class TestDummyCommand:
    """Verify behavior of the DummyCommand double."""

    def test_execution_sequence(self, test_session: contract.SessionContext) -> None:
        """Ensure execute runs send_request followed by read_response."""

        cmd = testing.DummyCommand()
        test_session.execute(cmd)

        assert cmd.call_sequence == ["send_request", "read_response"]

    def test_simulated_errors(self, test_session: contract.SessionContext) -> None:
        """Ensure send_request_error and read_response_error raise properly."""

        err_cmd = testing.DummyCommand(send_request_error=config.CommandError("send failed"))
        with pytest.raises(config.CommandError, match="send failed"):
            test_session.execute(err_cmd)

        read_err_cmd = testing.DummyCommand(read_response_error=config.CommandError("read failed"))
        with pytest.raises(config.CommandError, match="read failed"):
            test_session.execute(read_err_cmd)


class TestDummySessionRunner:
    """Verify behavior of the DummySessionRunner double."""

    def test_run_invocation_recording(
        self,
        test_session: contract.SessionContext,
        dummy_router: testing.DummyRouter,
    ) -> None:
        """Ensure run records invocations with passed session and router."""

        runner = testing.DummySessionRunner()
        runner.run(test_session, dummy_router)

        assert len(runner.run_calls) == 1
        assert runner.run_calls[0] == (test_session, dummy_router)

    def test_simulated_run_error(
        self,
        test_session: contract.SessionContext,
        dummy_router: testing.DummyRouter,
    ) -> None:
        """Ensure run_error raises when run is invoked."""

        runner = testing.DummySessionRunner(run_error=config.DeclusorException("runner failed"))

        with pytest.raises(config.DeclusorException, match="runner failed"):
            runner.run(test_session, dummy_router)


class TestDummyApplication:
    """Verify behavior of the DummyApplication double."""

    def test_run_calls_recording(self) -> None:
        """Ensure run records SessionConfig calls."""

        cfg = testing.create_dummy_session_config()
        app = testing.DummyApplication()

        app.run(cfg)
        assert app.run_calls == [cfg]

    def test_register_plugin(self) -> None:
        """Ensure register adds implant to internal ImplantManager."""

        app = testing.DummyApplication()
        assert isinstance(app.implant_manager, core.ImplantManager)
        assert isinstance(app.transport_manager, core.TransportManager)

        app.implant_manager.register(testing.DummyImplant)
        assert testing.DummyImplant.name in app.implant_manager.names()

    def test_simulated_run_error(self) -> None:
        """Ensure run_error raises when run is invoked."""

        cfg = testing.create_dummy_session_config()
        app = testing.DummyApplication()
        app.run_error = config.ConnectionError("run failed")

        with pytest.raises(config.ConnectionError, match="run failed"):
            app.run(cfg)

    def test_collaborator_injection(self) -> None:
        """Ensure DummyApplication provides access to underlying collaborators."""

        app = testing.DummyApplication()
        assert app.router is not None
        assert app.view is not None
        assert app.input_source is not None


class TestDummyReadlineAdapter:
    """Verify behavior of the DummyReadlineAdapter test double."""

    def test_default_state(self) -> None:
        """Ensure DummyReadlineAdapter initializes with sane default attributes."""

        adapter = testing.DummyReadlineAdapter()

        assert adapter.is_available is True
        assert adapter.get_line_buffer() == ""
        assert adapter.get_completer() is None
        assert adapter.get_completer_delims() == ""
        assert adapter.bindings == []
        assert adapter.read_paths == []
        assert adapter.written_paths == []

    def test_positional_and_keyword_construction(self) -> None:
        """Ensure DummyReadlineAdapter supports positional and keyword initialization."""

        adapter_pos = testing.DummyReadlineAdapter(False, "test_buffer")
        assert adapter_pos.is_available is False
        assert adapter_pos.get_line_buffer() == "test_buffer"

        adapter_kw = testing.DummyReadlineAdapter(is_available=True, line_buffer="kw_buffer")
        assert adapter_kw.is_available is True
        assert adapter_kw.get_line_buffer() == "kw_buffer"

    def test_completer_and_delims_tracking(self) -> None:
        """Ensure set_completer and set_completer_delims record and return callbacks."""

        adapter = testing.DummyReadlineAdapter()

        def dummy_completer(text: str, state: int) -> str | None:
            return None

        adapter.set_completer(dummy_completer)
        assert adapter.get_completer() is dummy_completer

        adapter.set_completer(None)
        assert adapter.get_completer() is None

        adapter.set_completer_delims(" \t\n;")
        assert adapter.get_completer_delims() == " \t\n;"

    def test_parse_and_bind_tracking(self) -> None:
        """Ensure parse_and_bind appends binding lines to bindings list."""

        adapter = testing.DummyReadlineAdapter()

        adapter.parse_and_bind("tab: complete")
        adapter.parse_and_bind("set editing-mode emacs")

        assert adapter.bindings == ["tab: complete", "set editing-mode emacs"]

    def test_history_file_tracking_and_simulated_errors(self) -> None:
        """Ensure history file operations record paths and raise configured errors."""

        adapter = testing.DummyReadlineAdapter()

        adapter.read_history_file("/tmp/history.txt")
        assert adapter.read_paths == ["/tmp/history.txt"]

        adapter.write_history_file("/tmp/history.txt")
        assert adapter.written_paths == ["/tmp/history.txt"]

        adapter.read_error = PermissionError("Cannot read history")
        with pytest.raises(PermissionError, match="Cannot read history"):
            adapter.read_history_file("/tmp/history.txt")

        adapter.write_error = OSError("Disk write failed")
        with pytest.raises(OSError, match="Disk write failed"):
            adapter.write_history_file("/tmp/history.txt")

    def test_line_buffer_error(self) -> None:
        """Ensure get_line_buffer raises line_buffer_error when configured."""

        adapter = testing.DummyReadlineAdapter()
        adapter.line_buffer_error = RuntimeError("Buffer unavailable")

        with pytest.raises(RuntimeError, match="Buffer unavailable"):
            adapter.get_line_buffer()

    def test_is_available_setter(self) -> None:
        """Ensure is_available property can be dynamically toggled."""

        adapter = testing.DummyReadlineAdapter(is_available=True)
        assert adapter.is_available is True

        adapter.is_available = False
        assert adapter.is_available is False
