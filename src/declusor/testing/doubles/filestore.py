"""In-memory plugin file store double."""

import os
from collections.abc import Mapping
from pathlib import Path

from declusor import config, contract


class DummyPluginFileStore(contract.IPluginProcessor):
    """Fully-typed in-memory file store for client scripts, libraries, and modules."""

    def __init__(
        self,
        script_template: str = "#!/bin/sh\n# Host: {host}:{port}\n# Ack: {acknowledge}",
        library_bytes: bytes = b"dummy_library_payload",
        modules: dict[str, bytes] | None = None,
        libraries_map: dict[str, bytes] | None = None,
        filesystem: contract.PluginFilesystem | None = None,
    ) -> None:
        """Initialize in-memory plugin file store double with mock assets and filesystem."""

        self.script_template: str = script_template
        self.library_bytes: bytes = library_bytes
        self.modules: dict[str, bytes] = dict(modules) if modules is not None else {}
        self.libraries_map: dict[str, bytes] = dict(libraries_map) if libraries_map is not None else {"default.sh": library_bytes}
        self.missing_modules: set[str] = set()
        self.load_module_calls: list[str] = []
        self.load_library_calls: list[str] = []
        self.load_all_libraries_calls: int = 0
        self.render_calls: list[tuple[str, int, bytes, config.LauncherKind]] = []
        self.load_library_error: BaseException | None = None
        self.load_module_error: BaseException | None = None
        self.find_module_error: BaseException | None = None
        self.render_error: BaseException | None = None

        if filesystem is not None:
            self._filesystem = filesystem
        else:
            root = Path("/tmp/dummy_assets")
            self._filesystem = contract.PluginFilesystem(
                root=root,
                assets=root,
                launchers=root / "launchers",
                libraries=root / "libraries",
                modules=root / "modules",
            )

    @property
    def filesystem(self) -> contract.PluginFilesystem:
        """In-memory or mock plugin filesystem layout."""

        return self._filesystem

    def set_module(self, name: str, content: bytes) -> None:
        """Register a module name and content payload."""

        self.modules[name] = content

    def render_launcher(
        self,
        host: str,
        port: int,
        /,
        *,
        acknowledge: bytes = b"",
        kind: config.LauncherKind = config.LauncherKind.STAGELESS,
        transport_layer: config.TransportLayer = config.DEFAULT_TRANSPORT_LAYER,
        transport_key: bytes | None = None,
    ) -> bytes:
        """Render client script from configured template as bytes."""

        del transport_layer, transport_key

        if self.render_error is not None:
            raise self.render_error

        self.render_calls.append((host, port, acknowledge, kind))
        rendered_str = self.script_template.format(host=host, port=port, acknowledge=acknowledge.hex())

        return rendered_str.encode("utf-8")

    def find_module(self, module_name: str, /) -> Path | None:
        """Return path to requested module if configured or present."""

        if self.find_module_error is not None:
            raise self.find_module_error

        if module_name in self.missing_modules:
            return None

        clean_name = module_name.removeprefix("modules/").removeprefix(f"modules{os.sep}")
        if clean_name in self.missing_modules:
            return None

        if self.modules and module_name not in self.modules and clean_name not in self.modules:
            return None

        return (self._filesystem.modules / clean_name).resolve()

    def find_library(self, library_name: str, /) -> Path | None:
        """Return path to requested standard library."""

        return (self._filesystem.libraries / library_name).resolve()

    def load_library(self, library_path: Path | str, /) -> bytes:
        """Return configured standard library payload."""

        if self.load_library_error is not None:
            raise self.load_library_error

        rel_name = self._relative_asset_name(library_path, self._filesystem.libraries)
        self.load_library_calls.append(rel_name)

        return self.libraries_map.get(rel_name, self.library_bytes)

    def load_all_libraries(self) -> Mapping[str, bytes]:
        """Return all configured standard libraries."""

        if self.load_library_error is not None:
            raise self.load_library_error

        self.load_all_libraries_calls += 1

        return dict(self.libraries_map)

    def load_module(self, module_path: Path | str, /) -> bytes:
        """Return configured or synthesised module payload."""

        if self.load_module_error is not None:
            raise self.load_module_error

        rel_name = self._relative_asset_name(module_path, self._filesystem.modules)
        self.load_module_calls.append(rel_name)

        if rel_name in self.modules:
            return self.modules[rel_name]

        if str(module_path) in self.modules:
            return self.modules[str(module_path)]

        if self.modules:
            raise FileNotFoundError(f"Module {rel_name!r} not found in DummyPluginFileStore.")

        return f"module_bytes:{rel_name}".encode()

    @staticmethod
    def _relative_asset_name(asset_path: Path | str, base_dir: Path) -> str:
        """Return POSIX path relative to base_dir when contained, otherwise full POSIX path."""

        path_obj = Path(asset_path)
        try:
            return path_obj.relative_to(base_dir).as_posix()
        except ValueError:
            return path_obj.as_posix()
