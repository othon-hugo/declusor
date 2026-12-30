"""Template builders for scaffolded Declusor implant and transport packages."""

from textwrap import dedent


def _to_pascal_case(snake_name: str) -> str:
    """Convert a ``snake_case`` identifier to ``PascalCase``."""

    return "".join(part.capitalize() for part in snake_name.split("_") if part)


def _to_kebab_case(snake_name: str) -> str:
    """Convert a ``snake_case`` identifier to ``kebab-case``."""

    return snake_name.replace("_", "-")


def render_transport_files(name: str) -> dict[str, str]:
    """Return relative file paths and contents for a new transport package."""

    pascal = _to_pascal_case(name)
    kebab = _to_kebab_case(name)
    pkg_name = f"declusor_transport_{name}"
    dist_name = f"declusor-transport-{kebab}"
    ext_cls = f"{pascal}TransportExtension"
    cfg_cls = f"{pascal}TransportConfig"
    runtime_cls = f"{pascal}TransportRuntime"

    pyproject = dedent(
        f"""\
        [project]
        name = "{dist_name}"
        version = "0.1.0"
        description = "Custom {name} transport extension for Declusor."
        readme = "README.md"
        requires-python = ">=3.12,<4.0"
        dependencies = [
            "declusor>=0.3.1",
        ]

        [project.entry-points."declusor.transports"]
        {name} = "{pkg_name}:{ext_cls}"

        [project.optional-dependencies]
        testing = [
            "pytest>=8.3.4,<9",
        ]

        [build-system]
        requires = ["uv_build>=0.12.17,<0.13"]
        build-backend = "uv_build"

        [tool.uv]
        link-mode = "copy"

        [tool.uv.sources]
        declusor = {{ workspace = true }}

        [tool.ruff]
        target-version = "py312"
        line-length = 150

        [tool.ruff.lint]
        select = ["E", "F", "W", "I", "B", "UP"]

        [tool.mypy]
        python_version = "3.12"
        strict = true
        disallow_any_explicit = true
        show_error_codes = true
        warn_unused_ignores = true
        mypy_path = "../../../src:src:."

        [tool.pyright]
        extraPaths = [
            "src",
        ]
        """
    )

    readme = dedent(
        f"""\
        # `{name}` Transport

        Custom wire transport extension for Declusor (`{dist_name}`).

        ## Modules

        | Module | Responsibility |
        | :----- | :------------- |
        | `transport` | Implements `{ext_cls}` and `{runtime_cls}` over TCP primitives. |

        ## Design Principles

        1. Implement `contract.ITransportExtension` and `contract.ITransportRuntime` without coupling to concrete implants.
        2. Keep target-side connector templates under `src/{pkg_name}/templates/*.tmpl` and load them via `core.ConnectorTemplateStore`.
        3. Verify contract compliance with `testing.TransportConformanceTestSuite`.
        """
    )

    pkg_init = dedent(
        f'''\
        """Custom {name} transport extension package."""

        from .transport import {cfg_cls}, {ext_cls}, {runtime_cls}

        __all__ = [
            "{cfg_cls}",
            "{ext_cls}",
            "{runtime_cls}",
        ]
        '''
    )

    transport_py = dedent(
        f'''\
        """Custom {name} transport extension, runtime, and target-side connector."""

        import json
        from collections.abc import Mapping
        from pathlib import Path

        from declusor import config, contract, sdk, transport, util

        _TEMPLATES = sdk.ConnectorTemplateStore(
            "{pkg_name}",
            Path(__file__).resolve().parent / "templates",
            transport_name="{name}",
        )


        class {cfg_cls}(contract.ParsedArguments, total=False):
            """Transport-specific configuration options for {name}."""


        class {runtime_cls}(contract.ITransportRuntime):
            """Runtime for {name} connections."""

            def __init__(self, transport_config: contract.TransportConfig[{cfg_cls}], /) -> None:
                """Initialize the {name} transport runtime with validated configuration.

                Raises:
                    TypeError: If ``transport_config`` is ``None``.
                """

                if transport_config is None:
                    raise TypeError("{runtime_cls}: 'transport_config' cannot be None.")

                self._config = transport_config

            def create_listener(self) -> contract.ITransportListener:
                """Create and bind a ``TcpListener`` on the configured host and port."""

                return transport.TcpListener(self._config.host, self._config.port)

            def wrap_transport(self, base_transport: contract.ITransport, /) -> contract.ITransport:
                """Wrap ``base_transport`` with {name} framing or obfuscation."""

                if base_transport is None:
                    raise TypeError("{runtime_cls}.wrap_transport: 'base_transport' cannot be None.")

                if self._config.timeout is not None:
                    base_transport.timeout = self._config.timeout

                return base_transport

            def render_client_connector(
                self,
                target_runtime: contract.TargetRuntimeId,
                /,
                *,
                host: str | None = None,
                port: int | None = None,
            ) -> str:
                """Render the target-side client connector for ``target_runtime``."""

                effective_host = host if host is not None else self._config.effective_connect_host
                effective_port = port if port is not None else self._config.port
                validated_host = util.validate_host(effective_host, label="{name} transport host")
                validated_port = util.validate_port(effective_port, label="{name} transport port")

                return _TEMPLATES.render(
                    target_runtime,
                    host=json.dumps(validated_host),
                    port=validated_port,
                )


        class {ext_cls}(contract.ITransportExtension[{cfg_cls}]):
            """Transport extension providing {name} wire streams."""

            name = "{name}"
            """Unique transport identifier."""

            description = "Custom {name} transport extension for Declusor."
            """Human-readable transport description."""

            version = "0.1.0"
            """SemVer version string."""

            author = "Declusor Contributor"
            """Author identifier."""

            options_type = {cfg_cls}
            """Parsed options schema type."""

            supported_runtimes: frozenset[str] = _TEMPLATES.supported_runtimes
            """Target runtimes derived from embedded connector templates."""

            @classmethod
            def configure_parser(cls, parser: contract.IArgumentParser, /) -> None:
                """Register {name}-specific CLI arguments."""

                return None

            @classmethod
            def extract_options(cls, raw: Mapping[str, object], /) -> {cfg_cls}:
                """Extract typed {name} options from raw CLI arguments."""

                return {cfg_cls}()

            @classmethod
            def build_config(
                cls,
                host: str,
                port: int,
                options: {cfg_cls},
                /,
                *,
                timeout: float | None = None,
            ) -> contract.TransportConfig[{cfg_cls}]:
                """Build an immutable {name} transport configuration."""

                return contract.TransportConfig(
                    kind=cls.name,
                    host=host,
                    port=port,
                    options=options,
                    options_type=cls.options_type,
                    timeout=timeout,
                )

            @classmethod
            def validate(cls, transport_config: contract.TransportConfig[{cfg_cls}], /) -> None:
                """Validate {name} transport configuration invariants."""

                try:
                    util.validate_host(transport_config.host, label="{name} transport host")
                    util.validate_port(transport_config.port, label="{name} transport port")
                except (TypeError, ValueError) as error:
                    raise config.ParserError(str(error)) from error

            @classmethod
            def build_runtime(cls, transport_config: contract.TransportConfig[{cfg_cls}], /) -> contract.ITransportRuntime:
                """Build a ``{runtime_cls}`` from validated configuration."""

                return {runtime_cls}(transport_config)
        '''
    )

    connector_tmpl = dedent(
        """\
        import socket
        def _re(s, n):
            b = bytearray()
            while len(b) < n:
                c = s.recv(n - len(b))
                if not c:
                    return None
                b.extend(c)
            return bytes(b)
        class _Channel:
            def __init__(self, s):
                self._s = s
            def read_exact(self, n):
                return _re(self._s, n)
            def write(self, d):
                if d:
                    self._s.sendall(d)
            def close(self):
                try:
                    self._s.close()
                except OSError:
                    pass
        def _connect(sock=None):
            s = sock if sock is not None else socket.create_connection(({host}, {port}))
            try:
                return _Channel(s)
            except BaseException:
                try:
                    s.close()
                except OSError:
                    pass
                raise
        """
    )

    test_conformance = dedent(
        f'''\
        """Contract conformance tests for the {name} transport extension."""

        import pytest
        from declusor import contract, testing

        from {pkg_name} import {cfg_cls}, {ext_cls}


        class Test{pascal}TransportConformance(testing.TransportConformanceTestSuite[{cfg_cls}]):
            """Verify {ext_cls} conforms to all ITransportExtension invariants."""

            @pytest.fixture
            def transport_class(self) -> type[contract.ITransportExtension[{cfg_cls}]]:
                """Provide the {ext_cls} class under test."""

                return {ext_cls}
        '''
    )

    return {
        "pyproject.toml": pyproject,
        "README.md": readme,
        f"src/{pkg_name}/__init__.py": pkg_init,
        f"src/{pkg_name}/transport.py": transport_py,
        f"src/{pkg_name}/templates/python_connector.py.tmpl": connector_tmpl,
        "tests/__init__.py": f'"""Test suite for {dist_name}."""\n',
        "tests/test_conformance.py": test_conformance,
    }


def render_implant_files(name: str) -> dict[str, str]:
    """Return relative file paths and contents for a new implant package."""

    pascal = _to_pascal_case(name)
    kebab = _to_kebab_case(name)
    pkg_name = f"declusor_{name}"
    dist_name = f"declusor-{kebab}"
    ext_cls = f"{pascal}Implant"
    cfg_cls = f"{pascal}Config"
    runtime_cls = f"{pascal}Runtime"
    conn_cls = f"{pascal}Connection"
    renderer_cls = f"{pascal}Renderer"
    proc_cls = f"{pascal}Processor"

    pyproject = dedent(
        f"""\
        [project]
        name = "{dist_name}"
        version = "0.1.0"
        description = "Custom {name} client implant for Declusor."
        readme = "README.md"
        requires-python = ">=3.12,<4.0"
        dependencies = [
            "declusor>=0.3.1",
        ]

        [project.entry-points."declusor.implants"]
        {name} = "{pkg_name}:{ext_cls}"

        [project.optional-dependencies]
        testing = [
            "pytest>=8.3.4,<9",
        ]

        [build-system]
        requires = ["uv_build>=0.12.17,<0.13"]
        build-backend = "uv_build"

        [tool.uv]
        link-mode = "copy"

        [tool.uv.sources]
        declusor = {{ workspace = true }}

        [tool.ruff]
        target-version = "py312"
        line-length = 150

        [tool.ruff.lint]
        select = ["E", "F", "W", "I", "B", "UP"]

        [tool.ruff.lint.per-file-ignores]
        "assets/**" = ["F821", "UP"]

        [tool.ruff.format]
        exclude = ["assets/**"]

        [tool.mypy]
        python_version = "3.12"
        strict = true
        disallow_any_explicit = true
        show_error_codes = true
        warn_unused_ignores = true
        mypy_path = "../../../src:src:."
        exclude = ["assets/.*"]

        [tool.pyright]
        extraPaths = [
            "src",
        ]
        """
    )

    readme = dedent(
        f"""\
        # `{name}` Implant

        Custom autonomous client implant for Declusor (`{dist_name}`).

        ## Modules

        | Module | Responsibility |
        | :----- | :------------- |
        | `implant` | Implements `{ext_cls}`, `{runtime_cls}`, and `{proc_cls}`. |
        | `connection` | Implements `{conn_cls}` over `contract.ITransport`. |
        | `renderer` | Implements `{renderer_cls}` for remote operation formatting. |

        ## Design Principles

        1. Implement domain contracts (`IImplantExtension`, `IImplantRuntime`, `IConnection`, `IOperationRenderer`) decoupled from transports.
        2. Store target-side launchers, libraries, and modules under `assets/`.
        3. Verify contract compliance with `testing.ImplantConformanceTestSuite`.
        """
    )

    protocol = dedent(
        f"""\
        # `{name}` Wire Protocol

        Document the framing, handshake acknowledgments, and opcode semantics for `{name}` here.
        """
    )

    pkg_init = dedent(
        f'''\
        """Custom {name} implant extension package."""

        from .connection import {conn_cls}
        from .implant import {cfg_cls}, {ext_cls}, {proc_cls}, {runtime_cls}
        from .renderer import {renderer_cls}

        __all__ = [
            "{cfg_cls}",
            "{conn_cls}",
            "{ext_cls}",
            "{proc_cls}",
            "{renderer_cls}",
            "{runtime_cls}",
        ]
        '''
    )

    renderer_py = dedent(
        f'''\
        """Operation renderer for the {name} implant."""

        import shlex

        from declusor import config, contract


        class {renderer_cls}(contract.IOperationRenderer):
            """Render Declusor operations into target command strings for {name}."""

            def render_operation_command(self, opcode: config.OperationCode, /, *args: object) -> str | None:
                """Build the command string for a given operation code."""

                quoted = " ".join(shlex.quote(str(arg)) for arg in args)
                return f"{{opcode.value}} {{quoted}}".strip()
        '''
    )

    connection_py = dedent(
        f'''\
        """Connection state machine for the {name} implant."""

        from collections.abc import Generator

        from declusor import contract, util


        class {conn_cls}(contract.IConnection):
            """Framed connection lifecycle for {name} sessions."""

            def __init__(
                self,
                transport: contract.ITransport,
                renderer: contract.IOperationRenderer,
                processor: contract.IImplantProcessor,
                /,
                *,
                timeout: float | None = None,
            ) -> None:
                """Initialize connection with transport, renderer, and processor."""

                if transport is None:
                    raise TypeError("{conn_cls}: 'transport' cannot be None.")

                if renderer is None:
                    raise TypeError("{conn_cls}: 'renderer' cannot be None.")

                if processor is None:
                    raise TypeError("{conn_cls}: 'processor' cannot be None.")

                self._transport = transport
                self._renderer = renderer
                self._processor = processor
                self._state = contract.ConnectionState.CREATED

                if timeout is not None:
                    self._transport.timeout = util.validate_timeout(timeout, allow_zero=True, label="Timeout")

            @property
            def state(self) -> contract.ConnectionState:
                """Return the current connection lifecycle state."""

                return self._state

            @property
            def renderer(self) -> contract.IOperationRenderer:
                """Return the active operation renderer."""

                return self._renderer

            @property
            def peer_address(self) -> str:
                """Return the remote peer endpoint address."""

                return self._transport.peer_address

            @property
            def local_address(self) -> str:
                """Return the local bound endpoint address."""

                return self._transport.local_address

            @property
            def timeout(self) -> float | None:
                """Return the underlying transport timeout in seconds."""

                return self._transport.timeout

            @timeout.setter
            def timeout(self, value: float | None, /) -> None:
                """Set the underlying transport timeout in seconds."""

                self._transport.timeout = value

            def handshake(self) -> None:
                """Transition from CREATED to CONNECTED after negotiating the session."""

                self.ensure_can_handshake()
                self._state = contract.ConnectionState.CONNECTED

            def write(self, data: bytes, /) -> None:
                """Write bytes to the underlying transport when connected."""

                self.ensure_can_perform_io()
                self._transport.write(data)

            def read(self) -> Generator[bytes, None, None]:
                """Stream incoming chunks from the underlying transport."""

                self.ensure_can_perform_io()
                chunk = self._transport.read(4096)
                if chunk:
                    yield chunk

            def close(self) -> None:
                """Idempotently close the connection and its transport."""

                self._state = contract.ConnectionState.CLOSED
                self._transport.close()
        '''
    )

    implant_py = dedent(
        f'''\
        """Custom {name} implant extension, runtime, and asset processor."""

        from collections.abc import Mapping
        from pathlib import Path
        from types import MappingProxyType
        from typing import Final

        from declusor import config, contract, sdk

        from .connection import {conn_cls}
        from .renderer import {renderer_cls}

        _DEFAULT_ROOT = Path(__file__).resolve().parents[2]
        _CLIENT_FILENAME: Final[str] = "{name}_client.py"
        _STAGER_FILENAME: Final[str] = "{name}_stager.py"


        class {cfg_cls}(contract.ParsedArguments, total=False):
            """Client-specific configuration options for {name}."""


        class {ext_cls}(contract.IImplantExtension[{cfg_cls}]):
            """Implant extension implementing the {name} agent."""

            name = "{name}"
            """Unique implant identifier."""

            description = "Custom {name} client implant for Declusor."
            """Human-readable implant description."""

            version = "0.1.0"
            """SemVer version string."""

            author = "Declusor Contributor"
            """Author identifier."""

            target_runtime = config.TargetRuntime.PYTHON.value
            """Target runtime environment identifier for M x N transport composition."""

            options_type = {cfg_cls}
            """Parsed options schema type."""

            routes = MappingProxyType(
                {{
                    config.OfficialRoute.COMMAND.value: sdk.OFFICIAL_ROUTES[config.OfficialRoute.COMMAND.value],
                    config.OfficialRoute.INFO.value: sdk.OFFICIAL_ROUTES[config.OfficialRoute.INFO.value],
                }}
            )
            """Immutable supported route table mappings."""

            supported_launcher_kinds: frozenset[config.LauncherKind] = frozenset(
                {{
                    config.LauncherKind.STAGELESS,
                }}
            )
            """Set of supported launcher delivery kinds."""

            @classmethod
            def configure_parser(cls, parser: contract.IArgumentParser, /) -> None:
                """Register {name}-specific CLI arguments."""

                return None

            @classmethod
            def extract_options(cls, raw: Mapping[str, object], /) -> {cfg_cls}:
                """Extract and construct typed options for {name}."""

                return {cfg_cls}()

            @classmethod
            def build_config(
                cls,
                host: str,
                port: int,
                options: {cfg_cls},
                /,
                filesystem: contract.ImplantFilesystem | None = None,
                mode: config.ExecutionMode = config.DEFAULT_EXECUTION_MODE,
            ) -> contract.ImplantConfig[{cfg_cls}]:
                """Build the {name} client configuration."""

                resolved_filesystem = filesystem or contract.ImplantFilesystem.from_root(_DEFAULT_ROOT)

                return contract.ImplantConfig(
                    kind=cls.name,
                    host=host,
                    port=port,
                    options=options,
                    options_type=cls.options_type,
                    filesystem=resolved_filesystem,
                    mode=mode,
                )

            @classmethod
            def validate(cls, implant_config: contract.ImplantConfig[{cfg_cls}], /) -> None:
                """Validate the {name} client configuration."""

                sdk.validate_implant_launchers(
                    implant_config,
                    client_filename=_CLIENT_FILENAME,
                    stager_filename=_STAGER_FILENAME,
                )

            @classmethod
            def build_runtime(
                cls,
                implant_config: contract.ImplantConfig[{cfg_cls}],
                /,
                *,
                client_connector: str = "",
            ) -> contract.IImplantRuntime:
                """Build the {name} runtime from implant configuration."""

                return {runtime_cls}(implant_config, client_connector=client_connector)


        class {proc_cls}(sdk.AssetProcessor):
            """Filesystem adapter for {name} launchers, libraries, and modules."""

            def __init__(
                self,
                filesystem: contract.ImplantFilesystem,
                library_extensions: tuple[str, ...] = (".py",),
                module_extensions: tuple[str, ...] = (".py",),
            ) -> None:
                """Initialize asset processor with filesystem paths and permitted extensions."""

                super().__init__(
                    filesystem,
                    library_extensions=library_extensions,
                    module_extensions=module_extensions,
                )

            def render_launcher(
                self,
                host: str,
                port: int,
                /,
                *,
                kind: config.LauncherKind = config.LauncherKind.STAGELESS,
                client_connector: str = "",
            ) -> bytes:
                """Read and return the client launcher script bytes."""

                filename = _STAGER_FILENAME if kind is config.LauncherKind.STAGED else _CLIENT_FILENAME
                launcher_path = self._filesystem.launchers / filename

                try:
                    return self.load_launcher_text(filename).encode("utf-8")
                except config.StorageValidationError as error:
                    raise config.LauncherDeliveryError(f"Failed to read launcher script: {{error}}", output_path=launcher_path) from error


        class {runtime_cls}(contract.IImplantRuntime):
            """Runtime adapter between {name} configuration and accepted transports."""

            DEFAULT_WRAPPER_TEMPLATE: Final[str] = "python3 -c '$DECLUSOR_SCRIPT'"
            """Default shell invocation template for stageless launcher."""

            def __init__(
                self,
                implant_config: contract.ImplantConfig[{cfg_cls}],
                /,
                *,
                client_connector: str = "",
            ) -> None:
                """Initialize {name} runtime with active configuration."""

                if implant_config is None:
                    raise TypeError("{runtime_cls}: 'implant_config' cannot be None.")

                self._implant_config = implant_config
                self._client_connector = client_connector
                self._renderer = {renderer_cls}()
                self._processor = {proc_cls}(implant_config.filesystem)

            @property
            def processor(self) -> contract.IImplantProcessor:
                """Return the {name} asset processor."""

                return self._processor

            @property
            def launcher(self) -> contract.LauncherDelivery:
                """Return the rendered client launcher delivery envelope."""

                kind = self._implant_config.launcher_kind
                script = self._processor.render_launcher(
                    self._implant_config.host,
                    self._implant_config.port,
                    kind=kind,
                    client_connector=self._client_connector,
                )

                return contract.LauncherDelivery(
                    script=script,
                    wrapper_template=self.DEFAULT_WRAPPER_TEMPLATE,
                    kind=kind,
                )

            def create_connection(self, transport: contract.ITransport, /) -> contract.IConnection:
                """Create a {name} connection for an accepted transport channel."""

                return {conn_cls}(transport, self._renderer, self._processor, timeout=self._implant_config.timeout)
        '''
    )

    client_py = dedent(
        f"""\
        # Minimal placeholder client launcher for {name}.
        print("{name} client placeholder")
        """
    )

    stager_py = dedent(
        f"""\
        # Minimal placeholder stager launcher for {name}.
        print("{name} stager placeholder")
        """
    )

    test_conformance = dedent(
        f'''\
        """Contract conformance tests for the {name} implant."""

        import pytest
        from declusor import contract, testing

        from {pkg_name} import {cfg_cls}, {ext_cls}


        class Test{pascal}ImplantConformance(testing.ImplantConformanceTestSuite[{cfg_cls}]):
            """Verify {ext_cls} strictly complies with the IImplantExtension contract."""

            @pytest.fixture
            def implant_class(self) -> type[contract.IImplantExtension[{cfg_cls}]]:
                """Provide the {ext_cls} class under test."""

                return {ext_cls}
        '''
    )

    return {
        "pyproject.toml": pyproject,
        "README.md": readme,
        "PROTOCOL.md": protocol,
        f"src/{pkg_name}/__init__.py": pkg_init,
        f"src/{pkg_name}/implant.py": implant_py,
        f"src/{pkg_name}/connection.py": connection_py,
        f"src/{pkg_name}/renderer.py": renderer_py,
        f"assets/launchers/{name}_client.py": client_py,
        f"assets/launchers/{name}_stager.py": stager_py,
        "assets/libraries/.gitkeep": "",
        "assets/modules/.gitkeep": "",
        "tests/__init__.py": f'"""Test suite for {dist_name}."""\n',
        "tests/test_conformance.py": test_conformance,
    }
