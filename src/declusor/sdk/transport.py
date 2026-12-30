"""Reusable lazy template store for transport target-side client connectors."""

import importlib.resources
from pathlib import Path
from string import Template
from typing import Final, Literal

from declusor import config, contract, util

_CONNECTOR_MARKER: Final[str] = "_connector."
_TEMPLATE_SUFFIX: Final[str] = ".tmpl"

type PlaceholderStyle = Literal["brace", "dollar"]


class ConnectorTemplateStore:
    """Lazy template-driven Single Source of Truth for a transport's target-side connectors.

    Discovers ``<runtime>_connector.<ext>.tmpl`` files on first access rather than
    at import time so misconfigured packages surface errors inside validation
    barriers instead of crashing module import.
    """

    def __init__(
        self,
        package_name: str,
        templates_dir: Path,
        /,
        *,
        transport_name: str,
        placeholder_style: PlaceholderStyle = "brace",
    ) -> None:
        """Initialize the lazy template store.

        Args:
            package_name: Importable Python package name for ``importlib.resources`` fallback.
            templates_dir: Filesystem path to the transport's ``templates/`` directory.
            transport_name: Identifier of the owning transport for contextual error messages.
            placeholder_style: Either ``'brace'`` (``str.format``) or ``'dollar'`` (``string.Template``).

        Raises:
            TypeError: If ``templates_dir`` is ``None``.
            ValueError: If ``package_name``, ``transport_name``, or ``placeholder_style`` is invalid.
        """

        if not package_name or not package_name.strip():
            raise ValueError("ConnectorTemplateStore: 'package_name' must be a non-empty string.")

        if templates_dir is None:
            raise TypeError("ConnectorTemplateStore: 'templates_dir' cannot be None.")

        if not transport_name or not transport_name.strip():
            raise ValueError("ConnectorTemplateStore: 'transport_name' must be a non-empty string.")

        if placeholder_style not in ("brace", "dollar"):
            raise ValueError(f"ConnectorTemplateStore: unsupported placeholder_style {placeholder_style!r}.")

        self._package_name = package_name
        self._templates_dir = templates_dir.resolve()
        self._transport_name = transport_name
        self._placeholder_style: PlaceholderStyle = placeholder_style
        self._runtime_to_filename: dict[str, str] | None = None
        self._template_cache: dict[str, str] = {}

    @property
    def supported_runtimes(self) -> frozenset[str]:
        """Target runtime identifiers derived lazily from discovered templates."""

        return frozenset(self._ensure_discovered())

    def supports(self, target_runtime: contract.TargetRuntimeId, /) -> bool:
        """Return whether a connector template exists for ``target_runtime``."""

        return str(target_runtime) in self._ensure_discovered()

    def render(self, target_runtime: contract.TargetRuntimeId, /, **params: object) -> str:
        """Render the embedded connector template for ``target_runtime`` with ``params``.

        Args:
            target_runtime: Target runtime identifier (``TargetRuntime`` enum or string).
            **params: Template substitution parameters.

        Returns:
            Stripped rendered connector code string.

        Raises:
            config.TransportError: If ``target_runtime`` has no template or formatting fails.
            config.TransportValidationError: If duplicate templates map to the same runtime.
        """

        runtime_key = str(target_runtime)
        mapping = self._ensure_discovered()
        filename = mapping.get(runtime_key)

        if filename is None:
            supported = util.format_choices(mapping) if mapping else "none"
            raise config.TransportError(
                f"Transport {self._transport_name!r} does not support target runtime {runtime_key!r}. Supported runtimes: {supported}.",
                transport_name=self._transport_name,
            )

        template = self._load_template(filename)

        try:
            if self._placeholder_style == "dollar":
                string_params = {key: str(value) for key, value in params.items()}
                return Template(template).substitute(string_params).strip()

            return template.format(**params).strip()
        except (KeyError, IndexError, ValueError) as error:
            raise config.TransportError(
                f"Transport {self._transport_name!r} failed to render template {filename!r}: {error}",
                transport_name=self._transport_name,
            ) from error

    def _ensure_discovered(self) -> dict[str, str]:
        """Lazily discover and cache connector templates on first access."""

        if self._runtime_to_filename is None:
            self._runtime_to_filename = _discover_connector_templates(
                self._templates_dir,
                package_name=self._package_name,
                transport_name=self._transport_name,
            )

        return self._runtime_to_filename

    def _load_template(self, filename: str, /) -> str:
        """Read and cache a connector template on this store instance."""

        cached = self._template_cache.get(filename)

        if cached is not None:
            return cached

        template_path = self._templates_dir / filename

        if template_path.is_file():
            content = template_path.read_text(encoding="utf-8")
        else:
            content = importlib.resources.files(self._package_name).joinpath("templates", filename).read_text(encoding="utf-8")

        self._template_cache[filename] = content

        return content


def _discover_connector_templates(
    templates_dir: Path,
    /,
    *,
    package_name: str = "",
    transport_name: str = "",
) -> dict[str, str]:
    """Map runtime identifiers to template filenames discovered on disk or via ``importlib.resources``."""

    mapping: dict[str, str] = {}

    if templates_dir.is_dir():
        entries: list[str] = [entry.name for entry in sorted(templates_dir.iterdir()) if entry.is_file()]
    elif package_name:
        try:
            resource_dir = importlib.resources.files(package_name).joinpath("templates")
            entries = sorted(entry.name for entry in resource_dir.iterdir() if entry.is_file())
        except (ModuleNotFoundError, FileNotFoundError, OSError):
            return mapping
    else:
        return mapping

    for name in entries:
        if not name.endswith(_TEMPLATE_SUFFIX) or _CONNECTOR_MARKER not in name:
            continue

        runtime_name = name.split(_CONNECTOR_MARKER, 1)[0].strip()

        if not runtime_name:
            continue

        if runtime_name in mapping:
            raise config.TransportValidationError(
                f"Duplicate connector template for target runtime {runtime_name!r}: {mapping[runtime_name]!r} and {name!r}.",
                transport_name=transport_name or None,
            )

        mapping[runtime_name] = name

    return mapping
