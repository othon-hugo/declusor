"""Unit tests for ImplantManager in declusor.core.implant."""

from collections.abc import Iterable
from pathlib import Path

import pytest

from declusor import config, contract, core, sdk, testing


class DummyValidPlugin(testing.DummyImplant):
    """Compliant test implant reusing DummyImplant with a minimal route map."""

    name = "dummy_valid"
    description = "A valid dummy implant for unit tests"
    routes = {"eval": sdk.OFFICIAL_ROUTES["eval"]}


def _write_synthetic_implant(
    tests_data_dir: Path,
    dest_dir: Path,
    *,
    name: str,
    description: str = "Synthetic drop-in implant",
    filename: str = "implant.py",
) -> Path:
    """Materialize a valid drop-in implant file from the shared static fixture."""

    template = (tests_data_dir / "implants" / "synthetic_implant" / "implant.py").read_text(encoding="utf-8")
    source = template.replace('name = "synthetic_implant"', f"name = {name!r}", 1).replace(
        'description = "Synthetic drop-in implant for core integration and E2E tests"',
        f"description = {description!r}",
        1,
    )
    dest_dir.mkdir(parents=True, exist_ok=True)
    target = dest_dir / filename
    target.write_text(source, encoding="utf-8")
    return target


class NotAPlugin:
    """Class that does not inherit from IImplantExtension."""

    name = "not_a_plugin"


class MissingAbstractMethods(contract.IImplantExtension[contract.ParsedArguments]):
    """Plugin subclass missing required abstract method implementations."""

    name = "missing_methods"
    target_runtime = config.TargetRuntime.PYTHON.value
    options_type = contract.ParsedArguments


class TestPluginValidation:
    """Tests verifying candidate class validation on ImplantManager."""

    def test_validate_implant__valid_compliant_plugin__passes_validation_without_error(self) -> None:
        """A compliant IImplantExtension subclass passes contract validation without error."""

        manager = core.ImplantManager()

        manager.validate_implant(DummyValidPlugin)

    def test_validate_implant__non_class_object__raises_plugin_validation_error(self) -> None:
        """Passing a non-class object raises ImplantValidationError."""

        manager = core.ImplantManager()

        with pytest.raises(config.ImplantValidationError, match="must be a class"):
            manager.validate_implant("not_a_class")  # type: ignore[arg-type]

    def test_validate_implant__class_not_subclassing_iplugin__raises_plugin_validation_error(self) -> None:
        """Passing a class not inheriting from IImplantExtension raises ImplantValidationError."""

        manager = core.ImplantManager()

        with pytest.raises(config.ImplantValidationError, match="must implement 'IImplantExtension'"):
            manager.validate_implant(NotAPlugin)

    def test_validate_implant__empty_string_name__raises_plugin_validation_error(self) -> None:
        """A plugin class with an empty string name raises ImplantValidationError."""

        class EmptyNamePlugin(DummyValidPlugin):
            name = ""

        manager = core.ImplantManager()

        with pytest.raises(config.ImplantValidationError, match="must define a non-empty string 'name'"):
            manager.validate_implant(EmptyNamePlugin)

    def test_validate_implant__whitespace_name__raises_plugin_validation_error(self) -> None:
        """A plugin class with only whitespace in name raises ImplantValidationError."""

        class WhitespaceNamePlugin(DummyValidPlugin):
            name = "   "

        manager = core.ImplantManager()

        with pytest.raises(config.ImplantValidationError, match="must define a non-empty string 'name'"):
            manager.validate_implant(WhitespaceNamePlugin)

    def test_validate_implant__non_string_name__raises_plugin_validation_error(self) -> None:
        """A plugin class with a non-string name raises ImplantValidationError."""

        class NonStringNamePlugin(DummyValidPlugin):
            name = 12345  # type: ignore[assignment]

        manager = core.ImplantManager()

        with pytest.raises(config.ImplantValidationError, match="must define a non-empty string 'name'"):
            manager.validate_implant(NonStringNamePlugin)

    def test_validate_implant__route_with_invalid_registration__raises_plugin_validation_error(self) -> None:
        """A plugin with a non-RouteRegistration route value is rejected."""

        class InvalidRoutesPlugin(DummyValidPlugin):
            routes = {"custom": "not a registration"}  # type: ignore[dict-item]

        manager = core.ImplantManager()

        with pytest.raises(config.ImplantValidationError, match="RouteRegistration"):
            manager.validate_implant(InvalidRoutesPlugin)

    def test_validate_implant__empty_route_name__raises_plugin_validation_error(self) -> None:
        """A plugin route name must be non-empty after trimming."""

        class EmptyRouteNamePlugin(DummyValidPlugin):
            routes = {"  ": sdk.OFFICIAL_ROUTES["eval"]}

        manager = core.ImplantManager()

        with pytest.raises(config.ImplantValidationError, match="non-empty string route names"):
            manager.validate_implant(EmptyRouteNamePlugin)

    def test_validate_implant__route_with_internal_whitespace__raises_plugin_validation_error(self) -> None:
        """Route names containing internal whitespace cannot be invoked and are rejected."""

        class WhitespaceRoutePlugin(DummyValidPlugin):
            routes = {"run cmd": sdk.OFFICIAL_ROUTES["eval"]}

        manager = core.ImplantManager()

        with pytest.raises(config.ImplantValidationError, match="cannot contain whitespace"):
            manager.validate_implant(WhitespaceRoutePlugin)

    def test_validate_implant__whitespace_equivalent_route_names__raises_plugin_validation_error(self) -> None:
        """Routes that normalize to the same name are rejected before application setup."""

        class DuplicateNormalizedRoutesPlugin(DummyValidPlugin):
            routes = {"custom": sdk.OFFICIAL_ROUTES["eval"], " custom ": sdk.OFFICIAL_ROUTES["eval"]}

        manager = core.ImplantManager()

        with pytest.raises(config.ImplantValidationError, match="duplicate normalized route 'custom'"):
            manager.validate_implant(DuplicateNormalizedRoutesPlugin)

    def test_validate_implant__reserved_route_name__raises_plugin_validation_error(self) -> None:
        """Plugins cannot replace the application-owned help and exit routes."""

        class ReservedRoutePlugin(DummyValidPlugin):
            routes = {"help": sdk.OFFICIAL_ROUTES["eval"]}

        manager = core.ImplantManager()

        with pytest.raises(config.ImplantValidationError, match="cannot override protected route 'help'"):
            manager.validate_implant(ReservedRoutePlugin)

    def test_validate_implant__unimplemented_abstract_methods__raises_plugin_validation_error_with_sorted_methods(
        self,
    ) -> None:
        """A plugin class with unimplemented abstract methods raises ImplantValidationError listing them."""

        manager = core.ImplantManager()

        with pytest.raises(config.ImplantValidationError) as exc_info:
            manager.validate_implant(MissingAbstractMethods)

        message = str(exc_info.value)
        assert "unimplemented abstract methods:" in message
        assert "build_config" in message
        assert "build_runtime" in message
        assert "configure_parser" in message
        assert "extract_options" in message
        assert "validate" in message

    def test_validate_implant__missing_name_attribute__raises_plugin_validation_error(self) -> None:
        """A plugin class without a 'name' attribute raises ImplantValidationError."""

        class MissingNamePlugin(contract.IImplantExtension[contract.ParsedArguments]):
            pass

        manager = core.ImplantManager()

        with pytest.raises(config.ImplantValidationError, match="must define a non-empty string 'name'"):
            manager.validate_implant(MissingNamePlugin)

    def test_validate_implant__none_name_attribute__raises_plugin_validation_error(self) -> None:
        """A plugin class with name set to None raises ImplantValidationError."""

        class NoneNamePlugin(DummyValidPlugin):
            name = None  # type: ignore[assignment]

        manager = core.ImplantManager()

        with pytest.raises(config.ImplantValidationError, match="must define a non-empty string 'name'"):
            manager.validate_implant(NoneNamePlugin)

    def test_validate_implant__positional_only__rejects_keyword_arguments(self) -> None:
        """The validate_implant method enforces positional-only parameter delivery."""

        manager = core.ImplantManager()

        with pytest.raises(TypeError, match="positional-only"):
            manager.validate_implant(candidate=DummyValidPlugin)  # type: ignore[call-arg]


class TestImplantManagerRegistration:
    """Tests verifying plugin registration and source tracking on ImplantManager."""

    def test_register__valid_plugin__records_source_and_makes_available_in_names(self) -> None:
        """Registering a plugin stores the class and exposes its name."""

        manager = core.ImplantManager()

        manager.register(DummyValidPlugin, source="custom_source")

        assert manager.get("dummy_valid") is DummyValidPlugin
        assert "dummy_valid" in manager.names()
        assert manager.get_source("dummy_valid") == "custom_source"

    def test_register__default_source__records_manual_source(self) -> None:
        """When source parameter is omitted, the default source label is 'manual'."""

        manager = core.ImplantManager()

        manager.register(DummyValidPlugin)

        assert manager.get_source("dummy_valid") == "manual"

    def test_register__duplicate_without_override__raises_extension_registration_error_with_source(self) -> None:
        """Registering an existing name without allow_override raises ExtensionRegistrationError indicating origin."""

        manager = core.ImplantManager()
        manager.register(DummyValidPlugin, source="first_origin")

        with pytest.raises(config.ExtensionRegistrationError, match="already registered from first_origin"):
            manager.register(DummyValidPlugin, source="second_origin", allow_override=False)

    def test_register__duplicate_with_override__replaces_instance_and_updates_source(self) -> None:
        """Registering an existing name with allow_override replaces the plugin and updates the source."""

        class ReplacementPlugin(DummyValidPlugin):
            description = "Replaced version"

        manager = core.ImplantManager()
        manager.register(DummyValidPlugin, source="original")
        manager.register(ReplacementPlugin, source="updated", allow_override=True)

        assert manager.get("dummy_valid") is ReplacementPlugin
        assert manager.get_source("dummy_valid") == "updated"

    def test_get_source__registered_plugin__returns_source_label(self) -> None:
        """get_source returns the registered source label for known plugins."""

        manager = core.ImplantManager()
        manager.register(DummyValidPlugin, source="tested_source")

        assert manager.get_source("dummy_valid") == "tested_source"

    def test_get_source__unregistered_plugin__returns_none(self) -> None:
        """get_source returns None for unregistered plugin names."""

        manager = core.ImplantManager()

        assert manager.get_source("nonexistent") is None

    def test_register__invalid_candidate__fails_validation_before_registration(self) -> None:
        """Registering an invalid candidate class fails validation without updating registry."""

        manager = core.ImplantManager()

        with pytest.raises(config.ImplantValidationError):
            manager.register(NotAPlugin)  # type: ignore[arg-type]

        assert manager.names() == ()

    def test_register__positional_only__rejects_keyword_arguments(self) -> None:
        """The register method enforces positional-only candidate plugin delivery."""

        manager = core.ImplantManager()

        with pytest.raises(TypeError, match="positional-only"):
            manager.register(implant=DummyValidPlugin)  # type: ignore[call-arg]

    def test_get_source_positional_only__rejects_keyword_arguments(self) -> None:
        """The get_source method enforces positional-only plugin name delivery."""

        manager = core.ImplantManager()
        manager.register(DummyValidPlugin)

        with pytest.raises(TypeError, match="positional-only"):
            manager.get_source(name="dummy_valid")  # type: ignore[call-arg]


class TestImplantManagerDirectoryDiscovery:
    """Tests verifying dynamic filesystem scanning in ImplantManager."""

    def test_load_from_directory__nonexistent_path__returns_empty_list(self, tmp_path: Path) -> None:
        """Attempting to scan a nonexistent directory returns an empty list."""

        manager = core.ImplantManager()

        loaded = manager.load_from_directory(tmp_path / "nonexistent")

        assert loaded == []

    def test_load_from_directory__file_path_target__returns_empty_list(self, tmp_path: Path) -> None:
        """Attempting to scan a file path instead of a directory returns an empty list."""

        target_file = tmp_path / "regular_file.txt"
        target_file.write_text("not a dir", encoding="utf-8")

        manager = core.ImplantManager()

        assert manager.load_from_directory(target_file) == []

    def test_load_from_directory__empty_directory__returns_empty_list(self, tmp_path: Path) -> None:
        """Scanning an empty directory returns an empty list."""

        manager = core.ImplantManager()

        assert manager.load_from_directory(tmp_path) == []

    def test_load_from_directory__hidden_or_dunder_subdirectories__are_ignored(self, tmp_path: Path) -> None:
        """Subdirectories starting with '.' or '_' are skipped during scanning."""

        hidden_dir = tmp_path / ".hidden_plugin"
        hidden_dir.mkdir()
        (hidden_dir / "implant.py").write_text("# hidden", encoding="utf-8")

        dunder_dir = tmp_path / "__pycache__"
        dunder_dir.mkdir()
        (dunder_dir / "implant.py").write_text("# dunder", encoding="utf-8")

        manager = core.ImplantManager()

        assert manager.load_from_directory(tmp_path) == []

    def test_load_from_directory__flat_layout_with_plugin_py__discovers_and_registers(
        self,
        tmp_path: Path,
        tests_data_dir: Path,
    ) -> None:
        """Discovers a plugin package having implant.py at its root."""

        _write_synthetic_implant(
            tests_data_dir,
            tmp_path / "custom_agent",
            name="custom_agent",
            description="Flat layout test plugin",
        )

        manager = core.ImplantManager()
        loaded = manager.load_from_directory(tmp_path)

        assert "custom_agent" in loaded
        assert manager.get("custom_agent").name == "custom_agent"
        assert manager.get_source("custom_agent") == "directory:custom_agent"

    def test_load_from_directory__package_with_init_py__discovers_and_registers(
        self,
        tmp_path: Path,
        tests_data_dir: Path,
    ) -> None:
        """Discovers a plugin package having __init__.py at its root."""

        _write_synthetic_implant(
            tests_data_dir,
            tmp_path / "init_agent",
            name="init_agent",
            description="Init layout test plugin",
            filename="__init__.py",
        )

        manager = core.ImplantManager()
        loaded = manager.load_from_directory(tmp_path)

        assert "init_agent" in loaded
        assert manager.get("init_agent").name == "init_agent"

    def test_load_from_directory__src_layout__discovers_and_registers(
        self,
        tmp_path: Path,
        tests_data_dir: Path,
    ) -> None:
        """Discovers a plugin structured using canonical src/<name>/ layout."""

        _write_synthetic_implant(
            tests_data_dir,
            tmp_path / "src_layout_agent" / "src" / "src_layout_agent",
            name="src_layout_agent",
            description="Canonical src layout test plugin",
            filename="__init__.py",
        )

        manager = core.ImplantManager()
        loaded = manager.load_from_directory(tmp_path)

        assert "src_layout_agent" in loaded
        assert manager.get("src_layout_agent").name == "src_layout_agent"

    def test_load_from_directory__subdirectory_without_plugin_entry__skipped(self, tmp_path: Path) -> None:
        """Directories containing no valid plugin entry points are skipped."""

        empty_folder = tmp_path / "not_a_plugin_folder"
        empty_folder.mkdir()
        (empty_folder / "random_file.txt").write_text("nothing here", encoding="utf-8")

        manager = core.ImplantManager()
        loaded = manager.load_from_directory(tmp_path)

        assert loaded == []

    def test_load_from_directory__invalid_plugin_class_in_file__skipped_without_raising(self, tmp_path: Path) -> None:
        """Directories defining invalid plugin classes are caught and skipped gracefully."""

        invalid_plugin_dir = tmp_path / "broken_plugin"
        invalid_plugin_dir.mkdir()

        broken_code = """from declusor import contract

class BrokenPlugin(contract.IImplantExtension[contract.ParsedArguments]):
    name = "broken_plugin"
    # Lacks all abstract methods!
"""
        (invalid_plugin_dir / "implant.py").write_text(broken_code, encoding="utf-8")

        manager = core.ImplantManager()
        loaded = manager.load_from_directory(tmp_path)

        assert loaded == []

    def test_load_from_directory__duplicate_with_allow_override_false__skips_duplicate_silently(
        self,
        tmp_path: Path,
        tests_data_dir: Path,
    ) -> None:
        """When allow_override is False, existing plugins are preserved and valid duplicates skipped."""

        manager = core.ImplantManager()
        manager.register(DummyValidPlugin, source="pre_existing")

        _write_synthetic_implant(
            tests_data_dir,
            tmp_path / "dummy_valid",
            name="dummy_valid",
            description="Duplicate plugin attempting to override",
        )

        with pytest.warns(config.DeclusorWarning, match="already registered from pre_existing"):
            loaded = manager.load_from_directory(tmp_path, allow_override=False)

        assert "dummy_valid" not in loaded
        assert manager.get("dummy_valid") is DummyValidPlugin
        assert manager.get_source("dummy_valid") == "pre_existing"

    def test_load_from_directory__positional_only__rejects_keyword_arguments(self, tmp_path: Path) -> None:
        """The load_from_directory method enforces positional-only directory parameter."""

        manager = core.ImplantManager()

        with pytest.raises(TypeError, match="positional-only"):
            manager.load_from_directory(directory=tmp_path)  # type: ignore[call-arg]


class TestImplantManagerEntryPointDiscovery:
    """Tests verifying Python Entry Points discovery on ImplantManager."""

    def test_load_from_entry_points__valid_entry_points__registers_discovered_plugins(self) -> None:
        """Discovers and registers valid plugins exposed via Python entry points."""

        entry_point = testing.DummyEntryPoint(name="valid_ep", target=DummyValidPlugin)
        observed_groups: list[str] = []

        def loader(*, group: str) -> Iterable[contract.IEntryPoint[contract.ImplantExtensionType]]:
            observed_groups.append(group)
            return [entry_point]

        manager = core.ImplantManager()
        loaded = manager.load_from_entry_points(entry_points_loader=loader)

        assert "dummy_valid" in loaded
        assert manager.get("dummy_valid") is DummyValidPlugin
        assert manager.get_source("dummy_valid") == "entry_point:valid_ep"
        assert observed_groups == [config.IMPLANT_ENTRY_POINT_GROUP]

    def test_load_from_entry_points__loader_raising_exception__returns_empty_list(self) -> None:
        """When entry_points_loader raises an exception, it is caught and returns empty list."""

        def failing_loader(*, group: str) -> Iterable[contract.IEntryPoint[contract.ImplantExtensionType]]:
            raise RuntimeError("metadata discovery failed")

        manager = core.ImplantManager()
        loaded = manager.load_from_entry_points(entry_points_loader=failing_loader)

        assert loaded == []

    def test_load_from_entry_points__entry_point_load_failure__skips_failing_entry_point(self) -> None:
        """An entry point that raises during .load() is skipped gracefully."""

        failing_ep = testing.DummyEntryPoint[contract.ImplantExtensionType](
            name="broken_ep",
            target=DummyValidPlugin,
            load_error=ImportError("module not found"),
        )
        working_ep = testing.DummyEntryPoint[contract.ImplantExtensionType](name="good_ep", target=DummyValidPlugin)

        def loader(*, group: str) -> Iterable[contract.IEntryPoint[contract.ImplantExtensionType]]:
            return [failing_ep, working_ep]

        manager = core.ImplantManager()
        loaded = manager.load_from_entry_points(entry_points_loader=loader)

        assert loaded == ["dummy_valid"]

    def test_load_from_entry_points__entry_point_registration_error__skips_invalid_entry_point(self) -> None:
        """An entry point producing an invalid candidate class is skipped during validation."""

        bad_ep = testing.DummyEntryPoint[contract.ImplantExtensionType](name="bad_ep", target=NotAPlugin)  # type: ignore[arg-type]

        def loader(*, group: str) -> Iterable[contract.IEntryPoint[contract.ImplantExtensionType]]:
            return [bad_ep]

        manager = core.ImplantManager()
        loaded = manager.load_from_entry_points(entry_points_loader=loader)

        assert loaded == []

    def test_load_from_entry_points__custom_group__queries_specified_entry_point_group(self) -> None:
        """Queries the specified entry point group string."""

        observed_groups: list[str] = []

        def loader(*, group: str) -> Iterable[contract.IEntryPoint[contract.ImplantExtensionType]]:
            observed_groups.append(group)
            return []

        manager = core.ImplantManager()
        manager.load_from_entry_points(group="custom.group", entry_points_loader=loader)

        assert observed_groups == ["custom.group"]


class TestImplantManagerDiscoveryPrecedence:
    """Tests verifying multi-tier discovery and precedence in ImplantManager."""

    def test_discover__builtins_enabled__discovers_builtin_plugins(self) -> None:
        """discover() loads repository built-in plugins (shell_socket and py_socket)."""

        manager = core.ImplantManager()
        manager.discover(enable_entry_points=False)

        names = manager.names()
        assert "shell_socket" in names
        assert "py_socket" in names

    def test_discover__entry_points_disabled__skips_entry_point_discovery(self) -> None:
        """When enable_entry_points is False, the entry points loader is not queried."""

        queried = False

        def loader(*, group: str) -> Iterable[contract.IEntryPoint[contract.ImplantExtensionType]]:
            nonlocal queried
            queried = True
            return []

        manager = core.ImplantManager()
        manager.discover(enable_entry_points=False, entry_points_loader=loader)

        assert queried is False

    def test_discover__custom_search_dirs__loads_plugins_from_specified_paths(
        self,
        tmp_path: Path,
        tests_data_dir: Path,
    ) -> None:
        """Passing search_dirs to discover() loads drop-in plugins from those paths."""

        _write_synthetic_implant(
            tests_data_dir,
            tmp_path / "custom_dir_plugin",
            name="cli_discovered_agent",
            description="CLI discovered test plugin",
        )

        manager = core.ImplantManager()
        manager.discover([tmp_path], enable_entry_points=False)

        assert "cli_discovered_agent" in manager.names()
        assert manager.get_source("cli_discovered_agent") == "custom-cli:custom_dir_plugin"

    def test_discover__nonexistent_search_dirs__skips_silently(self, tmp_path: Path) -> None:
        """Nonexistent directories in search_dirs are skipped without raising errors."""

        manager = core.ImplantManager()
        manager.discover([tmp_path / "does_not_exist"], enable_entry_points=False)

        # Standard discovery still completes without error
        assert "shell_socket" in manager.names()

    def test_discover__returns_self_instance_for_call_chaining(self) -> None:
        """discover() returns the ImplantManager instance to allow method chaining."""

        manager = core.ImplantManager()
        result = manager.discover(enable_entry_points=False)

        assert result is manager

    def test_discover__custom_search_dirs_overrides_builtin_plugin(
        self,
        tmp_path: Path,
        tests_data_dir: Path,
    ) -> None:
        """Explicit search_dirs take precedence over built-in plugins with identical names."""

        _write_synthetic_implant(
            tests_data_dir,
            tmp_path / "shell_socket",
            name="shell_socket",
            description="Custom CLI shell override",
        )

        manager = core.ImplantManager()
        manager.discover([tmp_path], enable_entry_points=False)

        assert manager.get("shell_socket").description == "Custom CLI shell override"
        assert manager.get_source("shell_socket") == "custom-cli:shell_socket"

    def test_discover__entry_point_overrides_builtin_plugin(self) -> None:
        """Entry points take precedence over repository built-in plugins with identical names."""

        class EntryPointShellPlugin(DummyValidPlugin):
            name = "shell_socket"
            description = "Entry point shell override"

        ep = testing.DummyEntryPoint[contract.ImplantExtensionType](name="shell_socket_ep", target=EntryPointShellPlugin)

        def loader(*, group: str) -> Iterable[contract.IEntryPoint[contract.ImplantExtensionType]]:
            return [ep]

        manager = core.ImplantManager()
        manager.discover(enable_entry_points=True, entry_points_loader=loader)

        assert manager.get("shell_socket").description == "Entry point shell override"
        assert manager.get_source("shell_socket") == "entry_point:shell_socket_ep"

    def test_discover__user_dropin_overrides_entry_point(
        self,
        tmp_path: Path,
        tests_data_dir: Path,
    ) -> None:
        """User drop-in plugins override entry-point plugins with the same identifier."""

        class EntryPointPlugin(DummyValidPlugin):
            name = "precedence_agent"
            description = "Entry point implementation"

        entry_point = testing.DummyEntryPoint[contract.ImplantExtensionType](name="precedence_agent", target=EntryPointPlugin)

        def loader(*, group: str) -> Iterable[contract.IEntryPoint[contract.ImplantExtensionType]]:
            return [entry_point]

        user_plugins = tmp_path / "user_plugins"
        _write_synthetic_implant(
            tests_data_dir,
            user_plugins / "precedence_agent",
            name="precedence_agent",
            description="User drop-in implementation",
        )

        manager = core.ImplantManager()
        manager.discover(enable_entry_points=True, entry_points_loader=loader, user_implants_dir=user_plugins)

        assert manager.get("precedence_agent").description == "User drop-in implementation"
        assert manager.get_source("precedence_agent") == "user-dropin:precedence_agent"

    def test_discover__custom_search_dirs_overrides_entry_point(
        self,
        tmp_path: Path,
        tests_data_dir: Path,
    ) -> None:
        """Explicit search_dirs take precedence over entry points with identical names."""

        class EntryPointPlugin(DummyValidPlugin):
            name = "contested_plugin"
            description = "Entry point version"

        ep = testing.DummyEntryPoint[contract.ImplantExtensionType](name="contested_ep", target=EntryPointPlugin)

        def loader(*, group: str) -> Iterable[contract.IEntryPoint[contract.ImplantExtensionType]]:
            return [ep]

        _write_synthetic_implant(
            tests_data_dir,
            tmp_path / "contested_plugin",
            name="contested_plugin",
            description="CLI custom dir version",
        )

        manager = core.ImplantManager()
        manager.discover([tmp_path], enable_entry_points=True, entry_points_loader=loader)

        assert manager.get("contested_plugin").description == "CLI custom dir version"
        assert manager.get_source("contested_plugin") == "custom-cli:contested_plugin"

    def test_discover__user_implants_dir__loads_plugins_when_directory_exists(
        self,
        tmp_path: Path,
        tests_data_dir: Path,
    ) -> None:
        """When USER_IMPLANTS_DIR exists, drop-in plugins are loaded with 'user-dropin' source."""

        user_plugins = tmp_path / "user_plugins"
        _write_synthetic_implant(
            tests_data_dir,
            user_plugins / "user_agent",
            name="user_agent",
            description="User drop-in agent",
        )

        manager = core.ImplantManager()
        manager.discover(enable_entry_points=False, user_implants_dir=user_plugins)

        assert "user_agent" in manager.names()
        assert manager.get_source("user_agent") == "user-dropin:user_agent"

    def test_discover__positional_only__rejects_keyword_arguments(self) -> None:
        """The discover method enforces positional-only search_dirs argument."""

        manager = core.ImplantManager()

        with pytest.raises(TypeError, match="positional-only"):
            manager.discover(search_dirs=[Path(".")])  # type: ignore[call-arg]

    def test_load_from_directory__invalid_higher_tier_same_dirname__preserves_lower_tier_module(
        self,
        tmp_path: Path,
        tests_data_dir: Path,
    ) -> None:
        """A failed higher-tier override sharing a directory name must not overwrite the lower-tier sys.modules entry."""

        import sys

        lower_dir = tmp_path / "lower"
        upper_dir = tmp_path / "upper"
        _write_synthetic_implant(tests_data_dir, lower_dir / "shared_agent", name="shared_agent", description="lower")
        upper_pkg = upper_dir / "shared_agent"
        upper_pkg.mkdir(parents=True)
        (upper_pkg / "implant.py").write_text("raise RuntimeError('broken override')\n", encoding="utf-8")

        manager = core.ImplantManager()
        manager.load_from_directory(lower_dir, source_label="built-in")
        surviving_cls = manager.get("shared_agent")
        original_module = sys.modules[surviving_cls.__module__]

        with pytest.warns(config.DeclusorWarning):
            manager.load_from_directory(upper_dir, source_label="custom-cli")

        assert manager.get("shared_agent") is surviving_cls
        assert sys.modules[surviving_cls.__module__] is original_module

    def test_validate_implant__mismatched_contract_api_version__raises_mismatch_error(self) -> None:
        """Extensions declaring an unsupported contract_api_version fail validation with ContractVersionMismatchError."""

        class _OldApiImplant(DummyValidPlugin):
            name = "old_api_imp"
            contract_api_version = config.CONTRACT_API_VERSION + 99

        manager = core.ImplantManager()

        with pytest.raises(config.ContractVersionMismatchError):
            manager.validate_implant(_OldApiImplant)

    def test_validate_implant__bad_options_type_or_non_classmethod__raises_validation_error(self) -> None:
        """Reject non-TypedDict options_type, padded names, and methods replaced with non-classmethods."""

        class _BadOptionsImplant(DummyValidPlugin):
            name = "bad_opts"
            options_type = str  # type: ignore[assignment]

        class _PaddedNameImplant(DummyValidPlugin):
            name = " padded "

        class _NonClassmethodImplant(DummyValidPlugin):
            name = "non_cm"
            configure_parser = None  # type: ignore[assignment]

        manager = core.ImplantManager()

        with pytest.raises(config.ImplantValidationError, match="options_type"):
            manager.validate_implant(_BadOptionsImplant)

        with pytest.raises(config.ImplantValidationError, match="whitespace"):
            manager.validate_implant(_PaddedNameImplant)

        with pytest.raises(config.ImplantValidationError, match="classmethod"):
            manager.validate_implant(_NonClassmethodImplant)

    def test_discover__empty_init_and_multi_src_package__falls_back_to_concrete_candidate(
        self,
        tmp_path: Path,
        tests_data_dir: Path,
    ) -> None:
        """Discovery continues past empty __init__.py and helper packages under src/ to find valid extensions."""

        # Case 1: empty __init__.py + sibling implant.py.
        empty_init_dir = tmp_path / "empty_init_ext"
        _write_synthetic_implant(tests_data_dir, empty_init_dir, name="fallback_agent", filename="implant.py")
        (empty_init_dir / "__init__.py").write_text("", encoding="utf-8")

        # Case 2: helper package src/common/ sorted before src/real_pkg/.
        multi_src = tmp_path / "multi_src_ext" / "src"
        (multi_src / "common").mkdir(parents=True)
        (multi_src / "common" / "__init__.py").write_text("VALUE = 1\n", encoding="utf-8")
        _write_synthetic_implant(tests_data_dir, multi_src / "real_pkg", name="multi_src_agent", filename="__init__.py")

        manager = core.ImplantManager()
        loaded = manager.load_from_directory(tmp_path, source_label="fallback-test")

        assert "fallback_agent" in loaded
        assert "multi_src_agent" in loaded

    def test_discover__crashing_sibling_and_punctuation_dirs_and_intra_tier_duplicate(
        self,
        tmp_path: Path,
        tests_data_dir: Path,
    ) -> None:
        """Faulty siblings warn and skip, hyphen/underscore dirs do not collide, and intra-tier duplicates warn."""

        # Broken plugin raising SystemExit.
        broken_dir = tmp_path / "aaa_exit_ext"
        broken_dir.mkdir()
        (broken_dir / "implant.py").write_text("raise SystemExit(2)\n", encoding="utf-8")

        # Hyphen vs underscore directory names.
        _write_synthetic_implant(tests_data_dir, tmp_path / "foo-bar", name="foo_dash")
        _write_synthetic_implant(tests_data_dir, tmp_path / "foo_bar", name="foo_under")

        # Intra-tier duplicate name.
        _write_synthetic_implant(tests_data_dir, tmp_path / "zzz_dup", name="foo_dash", description="shadowing attempt")

        manager = core.ImplantManager()
        with pytest.warns(config.DeclusorWarning):
            loaded = manager.load_from_directory(tmp_path, source_label="isolation-test")

        assert "foo_dash" in loaded
        assert "foo_under" in loaded
        assert manager.get("foo_dash").description != "shadowing attempt"

    def test_discover__preserves_manual_registration(self, tmp_path: Path, tests_data_dir: Path) -> None:
        """discover() preserves manual registrations even when a discovered tier declares the same name."""

        class _ManualShell(DummyValidPlugin):
            name = "shell_socket"
            description = "Manual override"

        manager = core.ImplantManager()
        manager.register(_ManualShell, source="manual")

        _write_synthetic_implant(tests_data_dir, tmp_path / "shell_socket", name="shell_socket", description="CLI override")
        manager.discover([tmp_path], enable_entry_points=False)

        assert manager.get("shell_socket") is _ManualShell
        assert manager.get_source("shell_socket") == "manual"
