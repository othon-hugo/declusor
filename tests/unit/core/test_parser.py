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
            supported_target_runtimes = frozenset({config.TargetRuntime.POSIX_SH.value})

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
        assert "Examples:\n  declusor 0.0.0.0 4444\n" in output
