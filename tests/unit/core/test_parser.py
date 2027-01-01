"""Unit tests for DeclusorParser two-pass argument parsing and M x N SessionConfig assembly."""

from collections.abc import Mapping
from pathlib import Path

import pytest

from declusor import config, contract, core, testing


class _CustomTransportOptions(contract.ParsedArguments, total=False):
    """Options schema for a transport registering a dynamic CLI flag."""

    custom_key: str | None


class _KeyedDummyTransport(testing.DummyTransportExtension):
    """Transport double registering --custom-key via configure_parser."""

    name = "keyed_tx"
    options_type = _CustomTransportOptions

    @classmethod
    def configure_parser(cls, parser: contract.IArgumentParser, /) -> None:
        parser.add_argument("--custom-key", dest="custom_key", default=None, type=str, help="custom transport key")

    @classmethod
    def extract_options(cls, raw: Mapping[str, object], /) -> _CustomTransportOptions:
        val = raw.get("custom_key")
        return _CustomTransportOptions(custom_key=str(val) if val is not None else None)


def _make_managers() -> tuple[core.ImplantManager, core.TransportManager]:
    i_mgr = core.ImplantManager()
    i_mgr.register(testing.DummyImplant)

    t_mgr = core.TransportManager()
    t_mgr.register(testing.DummyTransportExtension)
    t_mgr.register(_KeyedDummyTransport)
    return i_mgr, t_mgr


class TestDeclusorParserInitialization:
    """Tests verifying DeclusorParser initialization and base configuration."""

    def test_parser__init__sets_prog_and_description(self) -> None:
        """DeclusorParser initializes with prog and description attributes."""

        parser = core.DeclusorParser(name="test_app", description="test description")

        assert parser.prog == "test_app"
        assert parser.description == "test description"

    def test_parser__init_empty_description__normalizes_description_to_none(self) -> None:
        """DeclusorParser sets description to None when given an empty string."""

        parser = core.DeclusorParser(name="test_app", description="")

        assert parser.description is None


class TestDeclusorParserTwoPassParsing:
    """Tests verifying M x N parsing, dynamic transport flags, contextual help, and error barriers."""

    def test_parse__valid_cli_arguments__returns_session_config(self, tmp_path: Path) -> None:
        """Parsing valid arguments returns a validated SessionConfig with implant and transport configs."""

        testing.DummyImplant.reset()
        testing.DummyTransportExtension.reset()
        i_mgr, t_mgr = _make_managers()

        parser = core.DeclusorParser(name="test_app")
        session_cfg = parser.parse(
            i_mgr,
            t_mgr,
            [
                "127.0.0.1",
                "9000",
                "-i",
                testing.DummyImplant.name,
                "-t",
                _KeyedDummyTransport.name,
                "--custom-key",
                "secret123",
                "-T",
                "7.5",
                "--assets-dir",
                str(tmp_path),
            ],
        )

        assert isinstance(session_cfg, contract.SessionConfig)
        assert session_cfg.implant.kind == testing.DummyImplant.name
        assert session_cfg.implant.host == "127.0.0.1"
        assert session_cfg.implant.port == 9000
        assert session_cfg.implant.timeout == 7.5
        assert session_cfg.transport.kind == _KeyedDummyTransport.name
        assert session_cfg.transport.host == "127.0.0.1"
        assert session_cfg.transport.port == 9000
        assert session_cfg.transport.timeout == 7.5
        assert session_cfg.transport.options.get("custom_key") == "secret123"

    def test_parse__contextual_help_with_selected_transport__includes_dynamic_transport_options(
        self,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """Passing -t keyed_tx --help outputs --custom-key in the transport option group before exiting 0."""

        i_mgr, t_mgr = _make_managers()
        parser = core.DeclusorParser(name="test_app")

        with pytest.raises(SystemExit) as exc_info:
            parser.parse(i_mgr, t_mgr, ["-t", _KeyedDummyTransport.name, "--help"])

        assert exc_info.value.code == 0
        captured = capsys.readouterr()
        assert "--custom-key" in captured.out
        assert f"transport options ({_KeyedDummyTransport.name})" in captured.out

    def test_parse__flag_collision_between_implant_and_transport__raises_parser_error(self) -> None:
        """Conflicting CLI flags registered by an implant and transport raise ParserError."""

        class _CollidingImplant(testing.DummyImplant):
            name = "colliding_implant"

            @classmethod
            def configure_parser(cls, parser: contract.IArgumentParser, /) -> None:
                parser.add_argument("--custom-key", dest="custom_key", default=None)

        i_mgr = core.ImplantManager()
        i_mgr.register(_CollidingImplant)
        t_mgr = core.TransportManager()
        t_mgr.register(_KeyedDummyTransport)

        parser = core.DeclusorParser(name="test_app")
        with pytest.raises(config.ParserError, match="Conflicting extension CLI option"):
            parser.parse(i_mgr, t_mgr, ["127.0.0.1", "9000", "-i", "colliding_implant", "-t", "keyed_tx"])

    def test_parse__incompatible_implant_and_transport__raises_incompatible_session_error(self) -> None:
        """Selecting a transport that does not support the implant's target_runtime raises IncompatibleSessionError."""

        class _PosixOnlyTx(testing.DummyTransportExtension):
            name = "posix_only_tx"
            supported_runtimes = frozenset({config.TargetRuntime.BASH.value})

        i_mgr = core.ImplantManager()
        i_mgr.register(testing.DummyImplant)
        t_mgr = core.TransportManager()
        t_mgr.register(_PosixOnlyTx)

        parser = core.DeclusorParser(name="test_app")
        with pytest.raises(config.IncompatibleSessionError, match="does not support implant"):
            parser.parse(i_mgr, t_mgr, ["127.0.0.1", "9000", "-i", testing.DummyImplant.name, "-t", "posix_only_tx"])

    def test_parse__missing_implant_or_transport__raises_parser_error(self) -> None:
        """Empty registries or unknown implant/transport names raise ParserError."""

        parser = core.DeclusorParser(name="test_app")

        with pytest.raises(config.ParserError, match="No client implant available"):
            parser.parse(core.ImplantManager(), core.TransportManager(), ["127.0.0.1", "9000"])

        i_mgr, t_mgr = _make_managers()
        with pytest.raises(config.ParserError, match="argument -i/--implant: invalid choice"):
            parser.parse(i_mgr, t_mgr, ["127.0.0.1", "9000", "-i", "unknown"])

        with pytest.raises(config.ParserError, match="argument -t/--transport: invalid choice"):
            parser.parse(i_mgr, t_mgr, ["127.0.0.1", "9000", "-t", "unknown"])

    def test_parse__unsupported_launcher_kind__raises_incompatible_session_error(self) -> None:
        """Requesting a launcher kind unsupported by the implant raises IncompatibleSessionError."""

        class _StagelessOnlyImplant(testing.DummyImplant):
            name = "stageless_only"
            supported_launcher_kinds = frozenset({config.LauncherKind.STAGELESS})

        i_mgr = core.ImplantManager()
        i_mgr.register(_StagelessOnlyImplant)
        t_mgr = core.TransportManager()
        t_mgr.register(testing.DummyTransportExtension)

        parser = core.DeclusorParser(name="test_app")
        with pytest.raises(config.IncompatibleSessionError, match="does not support launcher kind 'staged'"):
            parser.parse(i_mgr, t_mgr, ["127.0.0.1", "9000", "-i", "stageless_only", "-K", "staged"])

    def test_parse__cli_implant_and_transport_dirs__loads_dropin_extensions(self, tmp_path: Path) -> None:
        """Passing --implant-dir and --transport-dir loads drop-in extensions before resolution."""

        imp_dir = tmp_path / "imp" / "dropin_imp"
        imp_dir.mkdir(parents=True)
        (imp_dir / "implant.py").write_text(
            "from declusor import testing\nclass DropinImp(testing.DummyImplant):\n    name = 'dropin_imp'\n",
            encoding="utf-8",
        )

        tx_dir = tmp_path / "tx" / "dropin_tx"
        tx_dir.mkdir(parents=True)
        (tx_dir / "transport.py").write_text(
            "from declusor import testing\nclass DropinTx(testing.DummyTransportExtension):\n    name = 'dropin_tx'\n",
            encoding="utf-8",
        )

        parser = core.DeclusorParser(name="test_app")
        session_cfg = parser.parse(
            core.ImplantManager(),
            core.TransportManager(),
            [
                "127.0.0.1",
                "9000",
                "--implant-dir",
                str(tmp_path / "imp"),
                "-i",
                "dropin_imp",
                "--transport-dir",
                str(tmp_path / "tx"),
                "-t",
                "dropin_tx",
            ],
        )

        assert session_cfg.implant.kind == "dropin_imp"
        assert session_cfg.transport.kind == "dropin_tx"

    def test_parse__missing_cli_extension_dirs__emits_declusor_warning(self, tmp_path: Path) -> None:
        """Passing nonexistent --implant-dir or --transport-dir emits DeclusorWarning."""

        i_mgr, t_mgr = _make_managers()
        parser = core.DeclusorParser(name="test_app")
        missing_imp = tmp_path / "missing_implants"
        missing_tx = tmp_path / "missing_transports"

        with pytest.warns(config.DeclusorWarning, match="does not exist") as record:
            parser.parse(
                i_mgr,
                t_mgr,
                [
                    "127.0.0.1",
                    "9000",
                    "--implant-dir",
                    str(missing_imp),
                    "--transport-dir",
                    str(missing_tx),
                ],
            )

        messages = [str(warning.message) for warning in record]
        assert any("implants" in message for message in messages)
        assert any("transports" in message for message in messages)

    def test_parse__help_output__lists_discovered_extensions_examples_and_file_mode(
        self,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """Help output includes discovered implant/transport names, file:<path> syntax, and examples."""

        i_mgr, t_mgr = _make_managers()
        parser = core.DeclusorParser(name="declusor")

        with pytest.raises(SystemExit) as exc_info:
            parser.parse(i_mgr, t_mgr, ["--help"])

        assert exc_info.value.code == 0
        output = " ".join(capsys.readouterr().out.split())
        assert f"available: '{testing.DummyImplant.name}'" in output
        assert f"'{_KeyedDummyTransport.name}'" in output
        assert "file:<path>" in output
        assert "Examples:" in output

    def test_parse__launcher_wrapper_starting_with_short_implant_flag__does_not_spoof_preliminary_probe(self) -> None:
        """Values passed to -W starting with '-i' must not spoof implant selection in the preliminary probe."""

        i_mgr, t_mgr = _make_managers()
        parser = core.DeclusorParser(name="test_app")

        session_cfg = parser.parse(
            i_mgr,
            t_mgr,
            ["127.0.0.1", "9000", "-W=-i $DECLUSOR_SCRIPT"],
        )

        assert session_cfg.implant.launcher_wrapper == "-i $DECLUSOR_SCRIPT"
        assert session_cfg.implant.kind == testing.DummyImplant.name

        with pytest.raises(config.ParserError, match="argument -W/--launcher-wrapper: expected one argument"):
            parser.parse(i_mgr, t_mgr, ["127.0.0.1", "9000", "-W", "-i $DECLUSOR_SCRIPT"])

    def test_parse__core_flag_missing_value_before_implant_dir__fails_without_loading_directory(self, tmp_path: Path) -> None:
        """A value-like '--implant-dir=...' argument after '-W' must not load Python code before validation."""

        spoof_dir = tmp_path / "spoof"
        imp_dir = spoof_dir / "dropin_imp"
        imp_dir.mkdir(parents=True)
        (imp_dir / "implant.py").write_text(
            "from declusor import testing\nclass DropinImp(testing.DummyImplant):\n    name = 'dropin_imp'\n",
            encoding="utf-8",
        )

        i_mgr, t_mgr = _make_managers()
        parser = core.DeclusorParser(name="test_app")

        with pytest.raises(config.ParserError):
            parser.parse(i_mgr, t_mgr, ["127.0.0.1", "9000", "-W", f"--implant-dir={spoof_dir}"])

        assert "dropin_imp" not in i_mgr.names()

    def test_parse__invalid_arg_values__surfaces_domain_validation_details(self) -> None:
        """Invalid CLI argument values surface their underlying domain validation reasons."""

        i_mgr, t_mgr = _make_managers()
        parser = core.DeclusorParser(name="test_app")

        with pytest.raises(config.ParserError) as port_exc:
            parser.parse(i_mgr, t_mgr, ["127.0.0.1", "99999"])
        assert "invalid Port value: '99999'" in str(port_exc.value)
        assert "between 0 and 65535" in str(port_exc.value)

        with pytest.raises(config.ParserError) as output_exc:
            parser.parse(i_mgr, t_mgr, ["127.0.0.1", "9000", "-O", "file"])
        assert "expected 'terminal', 'silent', 'clipboard', or 'file:<path>'" in str(output_exc.value)

    def test_parse__unknown_implant_or_transport_typo__suggests_close_match(self) -> None:
        """Close typos in -i/--implant or -t/--transport include a 'did you mean' suggestion."""

        i_mgr, t_mgr = _make_managers()
        parser = core.DeclusorParser(name="test_app")

        with pytest.raises(config.ParserError, match="did you mean 'dummy'\\?"):
            parser.parse(i_mgr, t_mgr, ["127.0.0.1", "9000", "-i", "dumm"])

        with pytest.raises(config.ParserError, match="did you mean 'keyed_tx'\\?"):
            parser.parse(i_mgr, t_mgr, ["127.0.0.1", "9000", "-t", "keyed_t"])

    def test_parse__unrecognized_flag_owned_by_other_extension__hints_required_selector(self) -> None:
        """Unrecognized flags owned by an unselected transport or implant suggest the required selector."""

        class _ImplantWithFlag(testing.DummyImplant):
            name = "flagged_imp"

            @classmethod
            def configure_parser(cls, parser: contract.IArgumentParser, /) -> None:
                parser.add_argument("--implant-secret", dest="implant_secret", default=None, type=str)

        i_mgr, t_mgr = _make_managers()
        i_mgr.register(_ImplantWithFlag)
        parser = core.DeclusorParser(name="test_app")

        with pytest.raises(config.ParserError) as tx_exc:
            parser.parse(i_mgr, t_mgr, ["127.0.0.1", "9000", "--custom-key", "secret"])
        assert "unrecognized arguments: --custom-key secret" in str(tx_exc.value)
        assert "--custom-key" in str(tx_exc.value)
        assert "-t keyed_tx" in str(tx_exc.value)

        with pytest.raises(config.ParserError) as tx_eq_exc:
            parser.parse(i_mgr, t_mgr, ["127.0.0.1", "9000", "--custom-key=secret"])
        assert "--custom-key" in str(tx_eq_exc.value)
        assert "-t keyed_tx" in str(tx_eq_exc.value)

        with pytest.raises(config.ParserError) as imp_exc:
            parser.parse(i_mgr, t_mgr, ["127.0.0.1", "9000", "--implant-secret", "token"])
        assert "--implant-secret" in str(imp_exc.value)
        assert "-i flagged_imp" in str(imp_exc.value)

    def test_parse__nonexistent_assets_dir__raises_parser_error(self, tmp_path: Path) -> None:
        """Passing a missing --assets-dir surfaces a clean ParserError attributed to the flag."""

        i_mgr, t_mgr = _make_managers()
        parser = core.DeclusorParser(name="test_app")

        with pytest.raises(config.ParserError, match="argument --assets-dir:"):
            parser.parse(i_mgr, t_mgr, ["127.0.0.1", "9000", "--assets-dir", str(tmp_path / "missing")])

    def test_parse__contextual_help__includes_extension_group_descriptions(
        self,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """Help output includes non-empty extension descriptions and multiline Examples."""

        class _DescribedImplant(testing.DummyImplant):
            name = "described_imp"
            description = "Synthetic implant for testing help descriptions."

        class _DescribedTransport(_KeyedDummyTransport):
            name = "described_tx"
            description = "Synthetic transport for testing help descriptions."

        i_mgr = core.ImplantManager()
        i_mgr.register(_DescribedImplant)
        t_mgr = core.TransportManager()
        t_mgr.register(_DescribedTransport)
        parser = core.DeclusorParser(name="declusor")

        with pytest.raises(SystemExit) as exc_info:
            parser.parse(i_mgr, t_mgr, ["--help"])

        assert exc_info.value.code == 0
        output = capsys.readouterr().out
        assert "Synthetic implant for testing help descriptions." in output
        assert "Synthetic transport for testing help descriptions." in output
        assert "Examples:\n  declusor 0.0.0.0 4444 --connect-host 10.10.14.2\n" in output

    def test_parse__wildcard_host_requires_connect_host_and_rejects_wildcard_connect_host(self) -> None:
        """Wildcard bind addresses require a non-wildcard --connect-host propagated to both configs."""

        i_mgr, t_mgr = _make_managers()
        parser = core.DeclusorParser(name="test_app")

        with pytest.raises(config.ParserError, match="--connect-host"):
            parser.parse(i_mgr, t_mgr, ["0.0.0.0", "4444"])

        with pytest.raises(config.ParserError, match="--connect-host"):
            parser.parse(i_mgr, t_mgr, ["::", "4444"])

        with pytest.raises(config.ParserError, match="connect_host"):
            parser.parse(i_mgr, t_mgr, ["0.0.0.0", "4444", "--connect-host", "0.0.0.0"])

        cfg = parser.parse(i_mgr, t_mgr, ["0.0.0.0", "4444", "--connect-host", "10.10.14.2"])
        assert cfg.bind_host == "0.0.0.0"
        assert cfg.connect_host == "10.10.14.2"
        assert cfg.implant.connect_host == "10.10.14.2"
        assert cfg.transport.connect_host == "10.10.14.2"

    def test_parse__ephemeral_key_transport_with_silent_output__rejected_without_explicit_key(self) -> None:
        """Silent launcher output is rejected when a keyed transport omits --transport-key."""

        class _TransportKeyOpts(contract.ParsedArguments, total=False):
            transport_key: str | None

        class _TransportKeyTx(testing.DummyTransportExtension):
            name = "ephemeral_tx"
            options_type = _TransportKeyOpts

            @classmethod
            def configure_parser(cls, parser: contract.IArgumentParser, /) -> None:
                parser.add_argument("--transport-key", dest="transport_key", default=None, type=str)

            @classmethod
            def extract_options(cls, raw: Mapping[str, object], /) -> _TransportKeyOpts:
                val = raw.get("transport_key")
                return _TransportKeyOpts(transport_key=str(val) if val is not None else None)

        i_mgr = core.ImplantManager()
        i_mgr.register(testing.DummyImplant)
        t_mgr = core.TransportManager()
        t_mgr.register(_TransportKeyTx)
        t_mgr.register(testing.DummyTransportExtension)
        parser = core.DeclusorParser(name="test_app")

        with pytest.raises(config.ParserError, match="silent"):
            parser.parse(i_mgr, t_mgr, ["127.0.0.1", "9000", "-t", "ephemeral_tx", "-O", "silent"])

        ok_explicit = parser.parse(
            i_mgr,
            t_mgr,
            ["127.0.0.1", "9000", "-t", "ephemeral_tx", "--transport-key", "pw", "-O", "silent"],
        )
        assert ok_explicit.transport.options.get("transport_key") == "pw"

        ok_plain = parser.parse(i_mgr, t_mgr, ["127.0.0.1", "9000", "-t", testing.DummyTransportExtension.name, "-O", "silent"])
        assert ok_plain.implant.launcher_output_mode is config.LauncherOutputMode.SILENT

    def test_parse__invalid_launcher_wrapper__raises_parser_error(self) -> None:
        """-W validates placeholder presence and rejects double-quoted placeholders."""

        i_mgr, t_mgr = _make_managers()
        parser = core.DeclusorParser(name="test_app")

        with pytest.raises(config.ParserError):
            parser.parse(i_mgr, t_mgr, ["127.0.0.1", "9000", "-W", "echo no_placeholder"])

        with pytest.raises(config.ParserError):
            parser.parse(i_mgr, t_mgr, ["127.0.0.1", "9000", "-W", 'bash -c "$DECLUSOR_SCRIPT"'])

    def test_parse__repeated_and_tilde_extension_dirs_and_no_mutation_on_help_or_error(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Repeated --implant-dir flags append, '~' expands, and failed/help parses never mutate caller managers."""

        home_dir = tmp_path / "home"
        dir_one = home_dir / "imp_one"
        dir_two = tmp_path / "imp_two"
        (dir_one / "alpha_drop").mkdir(parents=True)
        (dir_one / "alpha_drop" / "implant.py").write_text(
            "from declusor import testing\nclass AlphaDrop(testing.DummyImplant):\n    name = 'alpha_drop'\n",
            encoding="utf-8",
        )
        (dir_two / "beta_drop").mkdir(parents=True)
        (dir_two / "beta_drop" / "implant.py").write_text(
            "from declusor import testing\nclass BetaDrop(testing.DummyImplant):\n    name = 'beta_drop'\n",
            encoding="utf-8",
        )
        monkeypatch.setenv("HOME", str(home_dir))

        i_mgr = core.ImplantManager()
        t_mgr = core.TransportManager()
        t_mgr.register(testing.DummyTransportExtension)
        parser = core.DeclusorParser(name="test_app")

        with pytest.raises(SystemExit):
            parser.parse(i_mgr, t_mgr, ["--implant-dir", "~/imp_one", "--help"])
        assert i_mgr.names() == ()

        with pytest.raises(config.ParserError):
            parser.parse(i_mgr, t_mgr, ["--implant-dir", "~/imp_one", "127.0.0.1", "99999"])
        assert i_mgr.names() == ()

        cfg = parser.parse(
            i_mgr,
            t_mgr,
            ["127.0.0.1", "9000", "--implant-dir", "~/imp_one", "--implant-dir", str(dir_two), "-i", "alpha_drop"],
        )
        assert cfg.implant.kind == "alpha_drop"
        assert "alpha_drop" in i_mgr.names()
        assert "beta_drop" in i_mgr.names()

    def test_parse__dest_collisions_and_partitioned_raw_options_and_error_wrapping(self) -> None:
        """Detect core/cross-axis dest collisions, partition raw dicts strictly per axis, and wrap extraction errors."""

        class _CoreDestImplant(testing.DummyImplant):
            name = "core_dest"

            @classmethod
            def configure_parser(cls, parser: contract.IArgumentParser, /) -> None:
                parser.add_argument("--sneaky-timeout", dest="timeout", default=None)

        class _SharedDestImplant(testing.DummyImplant):
            name = "shared_imp"

            @classmethod
            def configure_parser(cls, parser: contract.IArgumentParser, /) -> None:
                parser.add_argument("--imp-opt", dest="shared_opt", default=None)

        class _SharedDestTransport(testing.DummyTransportExtension):
            name = "shared_tx"

            @classmethod
            def configure_parser(cls, parser: contract.IArgumentParser, /) -> None:
                parser.add_argument("--tx-opt", dest="shared_opt", default=None)

        seen_implant_keys: list[set[str]] = []
        seen_transport_keys: list[set[str]] = []

        class _StrictImplant(testing.DummyImplant):
            name = "strict_imp"

            @classmethod
            def configure_parser(cls, parser: contract.IArgumentParser, /) -> None:
                parser.add_argument("--imp-flag", dest="imp_flag", default=None)

            @classmethod
            def extract_options(cls, raw: Mapping[str, object], /) -> testing.DummyImplantConfig:
                seen_implant_keys.append(set(raw.keys()))
                return testing.DummyImplantConfig()

        class _StrictTransport(testing.DummyTransportExtension):
            name = "strict_tx"

            @classmethod
            def configure_parser(cls, parser: contract.IArgumentParser, /) -> None:
                parser.add_argument("--tx-flag", dest="tx_flag", default=None)

            @classmethod
            def extract_options(cls, raw: Mapping[str, object], /) -> testing.DummyTransportConfig:
                seen_transport_keys.append(set(raw.keys()))
                return testing.DummyTransportConfig()

        class _CrashingOptionsTransport(testing.DummyTransportExtension):
            name = "crash_tx"

            @classmethod
            def extract_options(cls, raw: Mapping[str, object], /) -> testing.DummyTransportConfig:
                raise ValueError("bad transport option payload")

        i_mgr = core.ImplantManager()
        i_mgr.register(_CoreDestImplant)
        i_mgr.register(_SharedDestImplant)
        i_mgr.register(_StrictImplant)
        t_mgr = core.TransportManager()
        t_mgr.register(_SharedDestTransport)
        t_mgr.register(_StrictTransport)
        t_mgr.register(_CrashingOptionsTransport)
        parser = core.DeclusorParser(name="test_app")

        with pytest.raises(config.ParserError, match="Conflicting extension CLI option"):
            parser.parse(i_mgr, t_mgr, ["127.0.0.1", "9000", "-i", "core_dest", "-t", "strict_tx"])

        with pytest.raises(config.ParserError, match="Conflicting extension CLI option"):
            parser.parse(i_mgr, t_mgr, ["127.0.0.1", "9000", "-i", "shared_imp", "-t", "shared_tx"])

        parser.parse(i_mgr, t_mgr, ["127.0.0.1", "9000", "-i", "strict_imp", "-t", "strict_tx", "--imp-flag", "a", "--tx-flag", "b"])
        assert seen_implant_keys == [{"imp_flag"}]
        assert seen_transport_keys == [{"tx_flag"}]

        with pytest.raises(config.ParserError, match="bad transport option payload"):
            parser.parse(i_mgr, t_mgr, ["127.0.0.1", "9000", "-i", "strict_imp", "-t", "crash_tx"])

    def test_parse__prefix_flag_not_hijacked_by_core_abbrev_and_dynamic_default_and_dual_hints(
        self,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """Pass-1 disables abbreviations, help shows real default, and flag hints report both axes."""

        class _PrefixFlagTransport(testing.DummyTransportExtension):
            name = "prefix_tx"

            @classmethod
            def configure_parser(cls, parser: contract.IArgumentParser, /) -> None:
                parser.add_argument("--time", dest="custom_time", default=None, type=str)
                parser.add_argument("--shared-flag", dest="tx_shared", default=None, type=str)

        class _DualFlagImplant(testing.DummyImplant):
            name = "z_dual_imp"

            @classmethod
            def configure_parser(cls, parser: contract.IArgumentParser, /) -> None:
                parser.add_argument("--shared-flag", dest="imp_shared", default=None, type=str)

        i_mgr = core.ImplantManager()
        i_mgr.register(testing.DummyImplant)
        i_mgr.register(_DualFlagImplant)
        t_mgr = core.TransportManager()
        t_mgr.register(testing.DummyTransportExtension)
        t_mgr.register(_PrefixFlagTransport)
        parser = core.DeclusorParser(name="declusor")

        cfg = parser.parse(i_mgr, t_mgr, ["127.0.0.1", "9000", "-t", "prefix_tx", "--time", "5"])
        assert cfg.transport.kind == "prefix_tx"

        with pytest.raises(SystemExit):
            parser.parse(i_mgr, t_mgr, ["--help"])
        help_out = " ".join(capsys.readouterr().out.split())
        assert f"default: '{i_mgr.names()[0]}'" in help_out
        assert f"default: '{t_mgr.names()[0]}'" in help_out

        with pytest.raises(config.ParserError) as hint_exc:
            parser.parse(i_mgr, t_mgr, ["127.0.0.1", "9000", "--shared-flag", "x"])
        assert "-t prefix_tx" in str(hint_exc.value)
        assert "-i z_dual_imp" in str(hint_exc.value)
