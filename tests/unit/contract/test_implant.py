"""Unit tests for the plugin contract interfaces and delivery envelopes."""

import inspect
from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest

from declusor import config, contract, testing


class TestImplantConfig:
    """Tests for ImplantConfig."""

    def test_implant_config_mutation__reassign_attribute__raises_frozen_instance_error(self, tmp_path: Path) -> None:
        """Verify ImplantConfig is frozen and rejects attribute reassignment."""

        fs = contract.ImplantFilesystem.from_root(tmp_path)
        implant_config = contract.ImplantConfig(
            kind="dummy",
            host="127.0.0.1",
            port=9000,
            options=contract.ParsedArguments(),
            options_type=contract.ParsedArguments,
            filesystem=fs,
        )

        with pytest.raises(FrozenInstanceError):
            implant_config.host = "10.0.0.1"  # type: ignore[misc]

    def test_implant_config_init__default_fields__populates_expected_defaults(self, tmp_path: Path) -> None:
        """Verify ImplantConfig assigns default values for optional fields."""

        fs = contract.ImplantFilesystem.from_root(tmp_path)
        implant_config = contract.ImplantConfig(
            kind="dummy",
            host="127.0.0.1",
            port=9000,
            options=contract.ParsedArguments(),
            options_type=contract.ParsedArguments,
            filesystem=fs,
        )

        assert implant_config.kind == "dummy"
        assert implant_config.host == "127.0.0.1"
        assert implant_config.port == 9000
        assert implant_config.filesystem == fs
        assert implant_config.mode == config.DEFAULT_EXECUTION_MODE
        assert implant_config.mode == config.ExecutionMode.CLI
        assert implant_config.timeout is None
        assert implant_config.launcher_kind == config.DEFAULT_LAUNCHER_KIND
        assert implant_config.launcher_kind == config.LauncherKind.STAGELESS
        assert implant_config.launcher_output_mode == config.DEFAULT_LAUNCHER_OUTPUT_MODE
        assert implant_config.launcher_output_mode == config.LauncherOutputMode.TERMINAL
        assert implant_config.launcher_output_path is None
        assert implant_config.launcher_wrapper is None
        assert implant_config.connect_host is None
        assert implant_config.effective_connect_host == "127.0.0.1"

    def test_implant_config_init__custom_values__stores_all_provided_attributes(self, tmp_path: Path) -> None:
        """Verify ImplantConfig stores custom values for all configurable fields."""

        fs = contract.ImplantFilesystem.from_root(tmp_path)
        output_path = tmp_path / "custom_launcher.sh"
        implant_config = contract.ImplantConfig(
            kind="custom_plugin",
            host="10.0.0.1",
            port=8443,
            options=contract.ParsedArguments(),
            options_type=contract.ParsedArguments,
            filesystem=fs,
            mode=config.ExecutionMode.CLI,
            timeout=10.5,
            launcher_kind=config.LauncherKind.STAGELESS,
            launcher_output_mode=config.LauncherOutputMode.FILE,
            launcher_output_path=output_path,
            launcher_wrapper="python3 -c '$DECLUSOR_SCRIPT'",
        )

        assert implant_config.kind == "custom_plugin"
        assert implant_config.host == "10.0.0.1"
        assert implant_config.port == 8443
        assert implant_config.filesystem == fs
        assert implant_config.mode == config.ExecutionMode.CLI
        assert implant_config.timeout == 10.5
        assert implant_config.launcher_kind == config.LauncherKind.STAGELESS
        assert implant_config.launcher_output_mode == config.LauncherOutputMode.FILE
        assert implant_config.launcher_output_path == output_path
        assert implant_config.launcher_wrapper == "python3 -c '$DECLUSOR_SCRIPT'"

    @pytest.mark.parametrize("bad_timeout", [float("nan"), float("inf"), float("-inf"), -1.0, 0.0, True])
    def test_implant_config_init__invalid_timeout__raises_value_error(
        self,
        tmp_path: Path,
        bad_timeout: float | bool,
    ) -> None:
        """Verify ImplantConfig rejects NaN, infinite, non-positive, and boolean timeouts."""

        fs = contract.ImplantFilesystem.from_root(tmp_path)

        with pytest.raises(ValueError, match="ImplantConfig.timeout must be finite and positive"):
            contract.ImplantConfig(
                kind="dummy",
                host="127.0.0.1",
                port=9000,
                options=contract.ParsedArguments(),
                options_type=contract.ParsedArguments,
                filesystem=fs,
                timeout=bad_timeout,
            )

    @pytest.mark.parametrize("bad_host", ["127.0.0.1/99", "[::1]", "127.0.0.1; id"])
    def test_implant_config_init__invalid_host__raises_value_error(self, tmp_path: Path, bad_host: str) -> None:
        """Verify ImplantConfig rejects host values containing slashes, brackets, or shell metacharacters."""

        fs = contract.ImplantFilesystem.from_root(tmp_path)

        with pytest.raises(ValueError, match="ImplantConfig.host"):
            contract.ImplantConfig(
                kind="dummy",
                host=bad_host,
                port=9000,
                options=contract.ParsedArguments(),
                options_type=contract.ParsedArguments,
                filesystem=fs,
            )

    @pytest.mark.parametrize("wildcard", ["0.0.0.0", "::"])
    def test_implant_config_init__wildcard_connect_host__raises_value_error(self, tmp_path: Path, wildcard: str) -> None:
        """Verify ImplantConfig rejects wildcard addresses as connect_host."""

        fs = contract.ImplantFilesystem.from_root(tmp_path)

        with pytest.raises(ValueError, match="ImplantConfig.connect_host"):
            contract.ImplantConfig(
                kind="dummy",
                host="0.0.0.0",
                port=9000,
                options=contract.ParsedArguments(),
                options_type=contract.ParsedArguments,
                filesystem=fs,
                connect_host=wildcard,
            )

    def test_implant_config_init__padded_kind_or_stray_output_path__raises_value_error(self, tmp_path: Path) -> None:
        """Verify ImplantConfig rejects padded kind and output_path outside FILE mode."""

        fs = contract.ImplantFilesystem.from_root(tmp_path)

        with pytest.raises(ValueError, match="ImplantConfig.kind"):
            contract.ImplantConfig(
                kind=" dummy ",
                host="127.0.0.1",
                port=9000,
                options=contract.ParsedArguments(),
                options_type=contract.ParsedArguments,
                filesystem=fs,
            )

        with pytest.raises(ValueError, match="launcher_output_path"):
            contract.ImplantConfig(
                kind="dummy",
                host="127.0.0.1",
                port=9000,
                options=contract.ParsedArguments(),
                options_type=contract.ParsedArguments,
                filesystem=fs,
                launcher_output_mode=config.LauncherOutputMode.TERMINAL,
                launcher_output_path=tmp_path / "out.sh",
            )

    @pytest.mark.parametrize("bad_port", [4444.5, True, "4444"])
    def test_implant_config_init__non_int_port__raises_value_error(
        self,
        tmp_path: Path,
        bad_port: object,
    ) -> None:
        """Verify ImplantConfig rejects float, bool, and string port values."""

        fs = contract.ImplantFilesystem.from_root(tmp_path)

        with pytest.raises(ValueError, match="ImplantConfig.port must be between"):
            contract.ImplantConfig(
                kind="dummy",
                host="127.0.0.1",
                port=bad_port,  # type: ignore[arg-type]
                options=contract.ParsedArguments(),
                options_type=contract.ParsedArguments,
                filesystem=fs,
            )


class TestLauncherDelivery:
    """Tests for LauncherDelivery."""

    def test_launcher_delivery_mutation__reassign_script__raises_frozen_instance_error(self) -> None:
        """Verify LauncherDelivery is frozen and rejects attribute reassignment."""

        delivery = contract.LauncherDelivery(script=b"echo original")

        with pytest.raises(FrozenInstanceError):
            delivery.script = b"echo mutated"  # type: ignore[misc]

    def test_launcher_delivery_init__default_fields__populates_expected_defaults(self) -> None:
        """Verify LauncherDelivery assigns expected defaults for output options."""

        delivery = contract.LauncherDelivery(script=b"echo hello")

        assert delivery.script == b"echo hello"
        assert delivery.kind == config.DEFAULT_LAUNCHER_KIND
        assert delivery.kind == config.LauncherKind.STAGELESS
        assert delivery.output_mode == config.DEFAULT_LAUNCHER_OUTPUT_MODE
        assert delivery.output_mode == config.LauncherOutputMode.TERMINAL
        assert delivery.output_path is None
        assert delivery.wrapper_template is None

    def test_launcher_delivery_text_and_str__utf8_script_bytes__decodes_to_string(self) -> None:
        """Verify LauncherDelivery decodes UTF-8 script bytes via text property and str representation."""

        delivery = contract.LauncherDelivery(script=b"echo 'decoded utf8'")

        assert delivery.text == "echo 'decoded utf8'"
        assert str(delivery) == "echo 'decoded utf8'"

    def test_launcher_delivery_init__custom_wrapper_template__stores_template_string(self) -> None:
        """Verify LauncherDelivery stores optional wrapper template string."""

        template = "python3 -c '$DECLUSOR_SCRIPT'"
        delivery = contract.LauncherDelivery(script=b"payload", wrapper_template=template)

        assert delivery.wrapper_template == template

    def test_launcher_delivery_wrapped_text__with_wrapper_template__substitutes_script(self) -> None:
        """Verify wrapped_text formats script payload into wrapper_template."""

        delivery = contract.LauncherDelivery(
            script=b"print('hello')",
            wrapper_template="python3 -c '$DECLUSOR_SCRIPT'",
        )

        assert delivery.wrapped_text == "python3 -c 'print('\"'\"'hello'\"'\"')'"
        assert str(delivery) == delivery.wrapped_text

    def test_launcher_delivery_wrapped_text__without_wrapper_template__returns_raw_text(self) -> None:
        """Verify wrapped_text returns raw text unchanged when wrapper_template is None."""

        delivery = contract.LauncherDelivery(script=b"echo raw")

        assert delivery.wrapped_text == "echo raw"
        assert str(delivery) == "echo raw"

    def test_launcher_delivery_wrapped_text__adjacent_single_quoted_or_nested_double_quotes__escapes_single_quotes(self) -> None:
        """Single-quoted placeholders escape single quotes even with adjacent code or nested double quotes."""

        delivery_adjacent = contract.LauncherDelivery(
            script=b"print('ok')",
            wrapper_template="python3 -c 'x=1;$DECLUSOR_SCRIPT'",
        )
        assert delivery_adjacent.wrapped_text == "python3 -c 'x=1;print('\"'\"'ok'\"'\"')'"

        delivery_nested = contract.LauncherDelivery(
            script=b"dead'beef",
            wrapper_template="python3 -c 'exec(bytes.fromhex(\"$DECLUSOR_SCRIPT\"))'",
        )
        assert delivery_nested.wrapped_text == "python3 -c 'exec(bytes.fromhex(\"dead'\"'\"'beef\"))'"

    def test_launcher_delivery_wrapped_text__unquoted_placeholder__wraps_in_posix_single_quotes(self) -> None:
        """Unquoted placeholders wrap payload in POSIX single quotes with embedded quotes escaped."""

        delivery = contract.LauncherDelivery(
            script=b"echo 'hi'",
            wrapper_template="bash -c $DECLUSOR_SCRIPT",
        )
        assert delivery.wrapped_text == "bash -c 'echo '\"'\"'hi'\"'\"''"

        delivery_flag = contract.LauncherDelivery(
            script=b"payload",
            wrapper_template="-i $DECLUSOR_SCRIPT",
        )
        assert delivery_flag.wrapped_text == "-i 'payload'"

    @pytest.mark.parametrize(
        "bad_template",
        [
            "python3 -c '$DECLUSOR_TYPO'",
            "echo no placeholder",
            'bash -c "$DECLUSOR_SCRIPT"',
            "bash -c `$DECLUSOR_SCRIPT`",
            "python3 -c '$DECLUSOR_SCRIPT",
            "echo '$DECLUSOR_SCRIPT'\\",
        ],
    )
    def test_launcher_delivery__unsafe_or_missing_placeholder_wrapper__raises_delivery_error(self, bad_template: str) -> None:
        """LauncherDelivery rejects missing placeholders, double quotes, backticks, unclosed quotes, and trailing backslash."""

        with pytest.raises(config.LauncherDeliveryError):
            contract.LauncherDelivery(
                script=b"echo hi",
                wrapper_template=bad_template,
            )

    def test_launcher_delivery_wrapped_text__preserves_double_dollar_and_other_vars(self) -> None:
        """Literal $$ and unrelated $VAR references in wrapper_template are preserved verbatim."""

        delivery = contract.LauncherDelivery(
            script=b"echo ok",
            wrapper_template="echo $$ $HOME; eval '$DECLUSOR_SCRIPT'",
        )
        assert delivery.wrapped_text == "echo $$ $HOME; eval 'echo ok'"

    def test_launcher_delivery_file_mode__with_output_path__instantiates_successfully(self, tmp_path: Path) -> None:
        """Verify LauncherDelivery allows FILE mode when output_path is provided."""

        target_file = tmp_path / "launcher.sh"
        delivery = contract.LauncherDelivery(
            script=b"echo hello",
            output_mode=config.LauncherOutputMode.FILE,
            output_path=target_file,
        )

        assert delivery.output_mode == config.LauncherOutputMode.FILE
        assert delivery.output_path == target_file

    def test_launcher_delivery_file_mode__without_output_path__raises_launcher_delivery_error(self) -> None:
        """Verify LauncherDelivery rejects FILE mode when output_path is None."""

        with pytest.raises(config.LauncherDeliveryError, match="output_path must be set when output_mode is FILE"):
            contract.LauncherDelivery(
                script=b"echo hello",
                output_mode=config.LauncherOutputMode.FILE,
                output_path=None,
            )

    def test_launcher_delivery_non_file_mode__with_output_path__raises_launcher_delivery_error(self, tmp_path: Path) -> None:
        """Verify LauncherDelivery rejects output_path when output_mode is not FILE."""

        with pytest.raises(config.LauncherDeliveryError, match="output_path is only valid when output_mode is FILE") as exc_info:
            contract.LauncherDelivery(
                script=b"echo hello",
                output_mode=config.LauncherOutputMode.TERMINAL,
                output_path=tmp_path / "out.sh",
            )

        assert exc_info.value.output_path == tmp_path / "out.sh"

    def test_launcher_delivery_clipboard_mode__without_output_path__instantiates_successfully(self) -> None:
        """Verify LauncherDelivery allows CLIPBOARD mode without requiring output_path."""

        delivery = contract.LauncherDelivery(
            script=b"echo hello",
            output_mode=config.LauncherOutputMode.CLIPBOARD,
        )

        assert delivery.output_mode == config.LauncherOutputMode.CLIPBOARD
        assert delivery.output_path is None

    def test_launcher_delivery_clipboard_mode__with_output_path__raises_launcher_delivery_error(self, tmp_path: Path) -> None:
        """Verify LauncherDelivery rejects output_path when output_mode is CLIPBOARD."""

        with pytest.raises(config.LauncherDeliveryError, match="output_path is only valid when output_mode is FILE"):
            contract.LauncherDelivery(
                script=b"echo hello",
                output_mode=config.LauncherOutputMode.CLIPBOARD,
                output_path=tmp_path / "out.sh",
            )


class TestIImplantExtension:
    """Tests for IImplantExtension interface."""

    def test_iplugin_extension_instantiation__direct_call__raises_type_error(self) -> None:
        """Verify IImplantExtension cannot be instantiated directly."""

        with pytest.raises(TypeError, match="Can't instantiate abstract class"):
            contract.IImplantExtension()  # type: ignore[abstract]

    def test_iplugin_extension_abstract_methods__defined_on_interface__matches_expected_set(self) -> None:
        """Verify IImplantExtension declares all required abstract classmethods."""

        expected_abstract_methods = {
            "configure_parser",
            "extract_options",
            "validate",
            "build_config",
            "build_runtime",
        }

        assert contract.IImplantExtension.__abstractmethods__ == expected_abstract_methods

    def test_iplugin_extension_subclass__missing_abstract_methods__raises_type_error_on_instantiation(self) -> None:
        """Verify incomplete subclass of IImplantExtension cannot be instantiated."""

        class IncompletePluginExtension(contract.IImplantExtension[contract.ParsedArguments]):
            pass

        with pytest.raises(TypeError, match="Can't instantiate abstract class"):
            IncompletePluginExtension()  # type: ignore[abstract]

    def test_iplugin_extension_concrete_double__implements_all_methods__can_be_instantiated(self) -> None:
        """Verify DummyImplant implements all abstract methods of IImplantExtension."""

        assert issubclass(testing.DummyImplant, contract.IImplantExtension)
        assert not testing.DummyImplant.__abstractmethods__

        instance = testing.DummyImplant()
        assert isinstance(instance, contract.IImplantExtension)
        assert instance.routes == testing.DummyImplant.routes

    def test_iplugin_extension__default_supported_launcher_kinds__is_stageless_frozenset(self) -> None:
        """Verify IImplantExtension base class defaults to stageless delivery only."""

        assert contract.IImplantExtension.supported_launcher_kinds == frozenset({config.LauncherKind.STAGELESS})
        assert getattr(contract.IImplantExtension.__dict__["capabilities"].__func__, "__final__", False) is True


class TestIImplantRuntime:
    """Tests for IImplantRuntime interface."""

    def test_iplugin_runtime_instantiation__direct_call__raises_type_error(self) -> None:
        """Verify IImplantRuntime cannot be instantiated directly."""

        with pytest.raises(TypeError, match="Can't instantiate abstract class"):
            contract.IImplantRuntime()  # type: ignore[abstract]

    def test_iplugin_runtime_abstract_methods__defined_on_interface__matches_expected_set(self) -> None:
        """Verify IImplantRuntime declares all required abstract methods and properties."""

        expected_abstract_methods = {
            "processor",
            "launcher",
            "create_connection",
        }

        assert contract.IImplantRuntime.__abstractmethods__ == expected_abstract_methods

    def test_iplugin_runtime_subclass__missing_abstract_methods__raises_type_error_on_instantiation(self) -> None:
        """Verify incomplete subclass of IImplantRuntime cannot be instantiated."""

        class IncompletePluginRuntime(contract.IImplantRuntime):
            pass

        with pytest.raises(TypeError, match="Can't instantiate abstract class"):
            IncompletePluginRuntime()  # type: ignore[abstract]

    def test_iplugin_runtime_concrete_double__implements_all_methods__can_be_instantiated(self) -> None:
        """Verify DummyImplantRuntime implements all abstract methods of IImplantRuntime."""

        runtime = testing.DummyImplantRuntime()

        assert isinstance(runtime, contract.IImplantRuntime)
        assert isinstance(runtime.processor, contract.IImplantProcessor)
        assert isinstance(runtime.launcher, contract.LauncherDelivery)


class TestIImplantProcessor:
    """Tests for IImplantProcessor interface."""

    def test_iplugin_processor_instantiation__direct_call__raises_type_error(self) -> None:
        """Verify IImplantProcessor cannot be instantiated directly."""

        with pytest.raises(TypeError, match="Can't instantiate abstract class"):
            contract.IImplantProcessor()  # type: ignore[abstract]

    def test_iplugin_processor_abstract_methods__defined_on_interface__matches_expected_set(self) -> None:
        """Verify IImplantProcessor declares all required abstract methods and properties."""

        expected_abstract_methods = {
            "filesystem",
            "load_all_libraries",
            "find_module",
            "find_library",
            "load_module",
            "load_library",
            "render_launcher",
        }

        assert contract.IImplantProcessor.__abstractmethods__ == expected_abstract_methods

    def test_iplugin_processor_subclass__missing_abstract_methods__raises_type_error_on_instantiation(self) -> None:
        """Verify incomplete subclass of IImplantProcessor cannot be instantiated."""

        class IncompletePluginProcessor(contract.IImplantProcessor):
            pass

        with pytest.raises(TypeError, match="Can't instantiate abstract class"):
            IncompletePluginProcessor()  # type: ignore[abstract]

    def test_iplugin_processor_concrete_double__implements_all_methods__can_be_instantiated(self) -> None:
        """Verify DummyImplantFileStore implements all abstract methods of IImplantProcessor."""

        processor = testing.DummyImplantFileStore()

        assert isinstance(processor, contract.IImplantProcessor)
        assert isinstance(processor.filesystem, contract.ImplantFilesystem)
        assert "acknowledge" not in inspect.signature(contract.IImplantProcessor.render_launcher).parameters
