"""Unit tests for framework exceptions and error hierarchies."""

from pathlib import Path

import pytest

from declusor import command, config, contract, core, presentation


class TestExceptionHierarchy:
    """Tests verifying inheritance hierarchies across all domain exceptions."""

    def test_declusor_exception__subclass__inherits_from_built_in_exception(self) -> None:
        """Verify DeclusorException inherits directly from built-in Exception."""

        assert issubclass(config.DeclusorException, Exception)

    def test_connection_exceptions__hierarchy__inherit_from_connection_error_and_declusor_exception(self) -> None:
        """Verify connection error family inherits from ConnectionError and DeclusorException."""

        assert issubclass(config.ConnectionError, config.DeclusorException)
        assert issubclass(config.ConnectionClosed, config.ConnectionError)
        assert issubclass(config.ConnectionTimeoutError, config.ConnectionError)
        assert issubclass(config.ConnectionHandshakeError, config.ConnectionError)

    def test_storage_exceptions__hierarchy__inherit_from_storage_error_and_declusor_exception(self) -> None:
        """Verify storage errors inherit from StorageError and DeclusorException."""

        assert issubclass(config.StorageError, config.DeclusorException)
        assert issubclass(config.StorageValidationError, config.StorageError)

    def test_command_exceptions__hierarchy__inherit_from_command_error_and_declusor_exception(self) -> None:
        """Verify command errors inherit from CommandError and DeclusorException."""

        assert issubclass(config.CommandError, config.DeclusorException)
        assert issubclass(config.CommandValidationError, config.CommandError)

    def test_implant_and_transport_exceptions__hierarchy__inherit_from_bases_and_declusor_exception(self) -> None:
        """Verify implant and transport errors inherit from their base classes and DeclusorException."""

        assert issubclass(config.ImplantError, config.DeclusorException)
        assert issubclass(config.ImplantNotFoundError, config.ImplantError)
        assert issubclass(config.ImplantValidationError, config.ImplantError)
        assert issubclass(config.LauncherDeliveryError, config.ImplantError)
        assert issubclass(config.TransportError, config.DeclusorException)
        assert issubclass(config.TransportNotFoundError, config.TransportError)
        assert issubclass(config.TransportValidationError, config.TransportError)

    def test_router_exceptions__hierarchy__inherit_from_router_error_and_declusor_exception(self) -> None:
        """Verify router errors inherit from RouterError and DeclusorException."""

        assert issubclass(config.RouterError, config.DeclusorException)
        assert issubclass(config.DuplicateRouteError, config.RouterError)

    def test_leaf_exceptions__hierarchy__inherit_from_declusor_exception(self) -> None:
        """Verify remaining domain exceptions inherit directly from DeclusorException."""

        assert issubclass(config.ParserError, config.DeclusorException)
        assert issubclass(config.PromptError, config.DeclusorException)
        assert issubclass(config.InvalidOperation, config.DeclusorException)


class TestDeclusorWarning:
    """Tests for DeclusorWarning diagnostic warning class."""

    def test_declusor_warning__subclass__inherits_from_warning(self) -> None:
        """Verify DeclusorWarning inherits from the built-in Warning class."""

        assert issubclass(config.DeclusorWarning, Warning)

    def test_declusor_warning__initialization__stores_description_and_formats_str(self) -> None:
        """Verify DeclusorWarning stores description and matches string representation."""

        warning = config.DeclusorWarning("experimental feature enabled")

        assert warning.description == "experimental feature enabled"
        assert str(warning) == "experimental feature enabled"

    def test_declusor_warning__keyword_argument__raises_type_error_due_to_positional_only(self) -> None:
        """Verify passing description as a keyword argument raises TypeError."""

        with pytest.raises(TypeError, match="positional-only"):
            config.DeclusorWarning(description="diagnostic message")  # type: ignore[call-arg]


class TestConnectionExceptions:
    """Tests for ConnectionError and its concrete subclasses."""

    def test_connection_closed__default_arguments__sets_standard_message_and_none_peer(self) -> None:
        """Verify ConnectionClosed defaults to standard message and None peer address."""

        err = config.ConnectionClosed()

        assert str(err) == "Connection is closed."
        assert err.peer_address is None

    def test_connection_closed__custom_arguments__stores_message_and_peer_address(self) -> None:
        """Verify ConnectionClosed preserves custom message and peer address."""

        err = config.ConnectionClosed("remote peer disconnected", peer_address="192.168.1.100:4444")

        assert str(err) == "remote peer disconnected"
        assert err.peer_address == "192.168.1.100:4444"

    def test_connection_timeout_error__default_arguments__stores_none_timeout_and_operation(self) -> None:
        """Verify ConnectionTimeoutError defaults timeout and operation to None."""

        err = config.ConnectionTimeoutError("socket read timed out")

        assert str(err) == "socket read timed out"
        assert err.timeout is None
        assert err.operation is None

    def test_connection_timeout_error__custom_arguments__stores_timeout_and_operation(self) -> None:
        """Verify ConnectionTimeoutError preserves timeout duration and operation name."""

        err = config.ConnectionTimeoutError("handshake timed out", timeout=5.0, operation="handshake")

        assert str(err) == "handshake timed out"
        assert err.timeout == 5.0
        assert err.operation == "handshake"

    def test_connection_handshake_error__default_arguments__sets_standard_message_and_none_tokens(self) -> None:
        """Verify ConnectionHandshakeError defaults to standard message and None tokens."""

        err = config.ConnectionHandshakeError()

        assert str(err) == "Handshake failed."
        assert err.expected_ack is None
        assert err.received_ack is None

    def test_connection_handshake_error__custom_tokens__stores_expected_and_received_acks(self) -> None:
        """Verify ConnectionHandshakeError preserves expected and received ACK tokens."""

        err = config.ConnectionHandshakeError(
            "handshake token mismatch",
            expected_ack=b"\x00\x01",
            received_ack=b"\xff\xfe",
        )

        assert str(err) == "handshake token mismatch"
        assert err.expected_ack == b"\x00\x01"
        assert err.received_ack == b"\xff\xfe"


class TestStorageExceptions:
    """Tests for StorageError and StorageValidationError."""

    def test_storage_error__string_path__converts_to_path_object(self) -> None:
        """Verify StorageError converts string path to Path instance."""

        err = config.StorageError("failed to write payload", path="/tmp/payload.bin")

        assert str(err) == "failed to write payload"
        assert err.path == Path("/tmp/payload.bin")
        assert isinstance(err.path, Path)

    def test_storage_error__path_instance__preserves_path_object(self) -> None:
        """Verify StorageError preserves provided Path instance."""

        expected_path = Path("/var/log/session.log")
        err = config.StorageError("permission denied", path=expected_path)

        assert str(err) == "permission denied"
        assert err.path == expected_path

    def test_storage_error__none_path__sets_path_to_none(self) -> None:
        """Verify StorageError defaults path to None when omitted."""

        err = config.StorageError("storage subsystem failure")

        assert str(err) == "storage subsystem failure"
        assert err.path is None

    def test_storage_validation_error__initialization__preserves_path_and_description(self) -> None:
        """Verify StorageValidationError populates path, description, and string representation."""

        err = config.StorageValidationError("relative path not allowed", path="../malicious.bin")

        assert str(err) == "relative path not allowed"
        assert err.description == "relative path not allowed"
        assert err.path == Path("../malicious.bin")

    def test_storage_validation_error__none_path__sets_path_to_none(self) -> None:
        """Verify StorageValidationError allows omitting path."""

        err = config.StorageValidationError("invalid filename")

        assert str(err) == "invalid filename"
        assert err.description == "invalid filename"
        assert err.path is None

    def test_storage_validation_error__hierarchy__instance_of_storage_error_and_declusor_exception(self) -> None:
        """Verify StorageValidationError is an instance of StorageError and DeclusorException."""

        err = config.StorageValidationError("corrupt asset header", path="/data/asset.dat")

        assert isinstance(err, config.StorageError)
        assert isinstance(err, config.DeclusorException)


class TestInvalidOperationException:
    """Tests for InvalidOperation exception."""

    def test_invalid_operation__initialization__formats_prefix_and_stores_description(self) -> None:
        """Verify InvalidOperation prepends 'invalid operation: ' to description."""

        err = config.InvalidOperation("session not established")

        assert err.description == "session not established"
        assert str(err) == "invalid operation: session not established"

    def test_invalid_operation__keyword_argument__raises_type_error_due_to_positional_only(self) -> None:
        """Verify passing description as a keyword argument raises TypeError."""

        with pytest.raises(TypeError, match="positional-only"):
            config.InvalidOperation(description="cannot execute")  # type: ignore[call-arg]


class TestCommandExceptions:
    """Tests for CommandError and CommandValidationError."""

    def test_command_error__defaults__stores_description_and_none_command_name(self) -> None:
        """Verify CommandError formats message and defaults command_name to None."""

        err = config.CommandError("unrecognized command verb")

        assert err.description == "unrecognized command verb"
        assert err.command_name is None
        assert str(err) == "command error: unrecognized command verb"

    def test_command_error__with_command_name__stores_command_name(self) -> None:
        """Verify CommandError preserves command_name when specified."""

        err = config.CommandError("dispatch failed", command_name="sysinfo")

        assert err.description == "dispatch failed"
        assert err.command_name == "sysinfo"
        assert str(err) == "command error: dispatch failed"

    def test_command_error__keyword_argument__raises_type_error_due_to_positional_only(self) -> None:
        """Verify passing description as a keyword argument raises TypeError."""

        with pytest.raises(TypeError, match="positional-only"):
            config.CommandError(description="syntax error")  # type: ignore[call-arg]

    def test_command_validation_error__defaults__stores_none_field_value_and_command_name(self) -> None:
        """Verify CommandValidationError defaults field, value, and command_name to None."""

        err = config.CommandValidationError("validation failed")

        assert err.description == "validation failed"
        assert err.field is None
        assert err.value is None
        assert err.command_name is None
        assert str(err) == "command error: validation failed"

    def test_command_validation_error__with_all_arguments__stores_attributes_and_satisfies_types(self) -> None:
        """Verify CommandValidationError preserves field, value, and command_name."""

        err = config.CommandValidationError(
            "port out of range",
            field="port",
            value=70000,
            command_name="listen",
        )

        assert err.description == "port out of range"
        assert err.field == "port"
        assert err.value == 70000
        assert err.command_name == "listen"
        assert isinstance(err, config.CommandError)
        assert isinstance(err, config.DeclusorException)
        assert str(err) == "command error: port out of range"

    def test_command_validation_error__keyword_argument_for_description__raises_type_error(self) -> None:
        """Verify passing description as a keyword argument raises TypeError."""

        with pytest.raises(TypeError, match="positional-only"):
            config.CommandValidationError(description="missing argument", field="cmd")  # type: ignore[call-arg]


class TestParserError:
    """Tests for ParserError exception."""

    def test_parser_error__initialization__formats_message_and_inherits_declusor_exception(self) -> None:
        """Verify ParserError formats standard message and inherits from DeclusorException."""

        err = config.ParserError("unrecognized option: --bad-flag")

        assert str(err) == "unrecognized option: --bad-flag"
        assert isinstance(err, config.DeclusorException)


class TestRouterExceptions:
    """Tests for RouterError and DuplicateRouteError."""

    def test_router_error__without_description__formats_route_only(self) -> None:
        """Verify RouterError formats route without description suffix."""

        err = config.RouterError("exec")

        assert err.route == "exec"
        assert err.description is None
        assert str(err) == "invalid route: 'exec'"

    def test_router_error__with_description__formats_route_and_description(self) -> None:
        """Verify RouterError formats route with parenthesized description."""

        err = config.RouterError("upload", "endpoint inactive")

        assert err.route == "upload"
        assert err.description == "endpoint inactive"
        assert str(err) == "invalid route: 'upload' (endpoint inactive)"

    def test_duplicate_route_error__default_description__formats_default_text(self) -> None:
        """Verify DuplicateRouteError formats standard default description."""

        err = config.DuplicateRouteError("exec")

        assert err.route == "exec"
        assert err.description == "route already exists."
        assert str(err) == "invalid route: 'exec' (route already exists.)"

    def test_duplicate_route_error__custom_description__formats_custom_text(self) -> None:
        """Verify DuplicateRouteError preserves custom description."""

        err = config.DuplicateRouteError("exec", "route already bound to py_socket")

        assert err.route == "exec"
        assert err.description == "route already bound to py_socket"
        assert str(err) == "invalid route: 'exec' (route already bound to py_socket)"

    def test_duplicate_route_error__hierarchy__instance_of_router_error_and_declusor_exception(self) -> None:
        """Verify DuplicateRouteError is an instance of RouterError and DeclusorException."""

        err = config.DuplicateRouteError("download")

        assert isinstance(err, config.RouterError)
        assert isinstance(err, config.DeclusorException)


class TestImplantAndTransportExceptions:
    """Tests for ImplantError, TransportError, and their concrete subclasses."""

    def test_implant_error__defaults_and_name__stores_attributes(self) -> None:
        """Verify ImplantError stores optional implant_name."""

        err_default = config.ImplantError("failed to load entry point")
        assert str(err_default) == "failed to load entry point"
        assert err_default.implant_name is None

        err_named = config.ImplantError("syntax error", implant_name="shell_socket")
        assert err_named.implant_name == "shell_socket"

    def test_implant_not_found_error__formatting__includes_available_implants(self) -> None:
        """Verify ImplantNotFoundError formats available implants cleanly."""

        err_empty = config.ImplantNotFoundError("missing_implant")
        assert err_empty.implant_name == "missing_implant"
        assert err_empty.available_implants == ()
        assert str(err_empty) == "Unknown implant 'missing_implant'. Available implants: none"

        err_list = config.ImplantNotFoundError("missing_implant", available_implants=["py_socket", "shell_socket"])
        assert err_list.available_implants == ("py_socket", "shell_socket")
        assert str(err_list) == "Unknown implant 'missing_implant'. Available implants: 'py_socket', 'shell_socket'"

    def test_implant_validation_error__attributes__stores_candidate_and_name(self) -> None:
        """Verify ImplantValidationError preserves candidate type and implant_name."""

        err = config.ImplantValidationError("invalid implant", implant_name="custom", candidate=dict)
        assert err.implant_name == "custom"
        assert err.candidate is dict

    def test_transport_exceptions__attributes__store_transport_context(self) -> None:
        """Verify TransportError, TransportNotFoundError, and TransportValidationError preserve context."""

        err_not_found = config.TransportNotFoundError("missing_tx", available_transports=["tcp", "xor"])
        assert err_not_found.transport_name == "missing_tx"
        assert err_not_found.available_transports == ("tcp", "xor")
        assert str(err_not_found) == "Unknown transport 'missing_tx'. Available transports: 'tcp', 'xor'"

        err_val = config.TransportValidationError("invalid transport", transport_name="bad_tx", candidate=dict)
        assert err_val.transport_name == "bad_tx"
        assert err_val.candidate is dict

    def test_launcher_delivery_error__attributes__converts_path_and_stores_implant_name(self) -> None:
        """Verify LauncherDeliveryError converts string output_path to Path and stores implant_name."""

        err = config.LauncherDeliveryError(
            "write permission denied",
            output_path="/tmp/stage/launcher.sh",
            implant_name="shell_socket",
        )

        assert str(err) == "write permission denied"
        assert err.output_path == Path("/tmp/stage/launcher.sh")
        assert err.implant_name == "shell_socket"


class TestPromptError:
    """Tests for PromptError exception."""

    def test_prompt_error__without_description__formats_argument_only(self) -> None:
        """Verify PromptError formats argument without description suffix."""

        err = config.PromptError("--unknown")

        assert err.argument == "--unknown"
        assert err.description is None
        assert str(err) == "invalid argument: '--unknown'"

    def test_prompt_error__with_description__formats_argument_and_description(self) -> None:
        """Verify PromptError formats argument with parenthesized description."""

        err = config.PromptError("-p", "missing port value")

        assert err.argument == "-p"
        assert err.description == "missing port value"
        assert str(err) == "invalid argument: '-p' (missing port value)"


class TestCatchAllDeclusorException:
    """Tests validating universal catchability via DeclusorException."""

    @pytest.mark.parametrize(
        "exc_instance",
        [
            config.ConnectionError("conn"),
            config.ConnectionClosed("closed"),
            config.ConnectionTimeoutError("timeout"),
            config.ConnectionHandshakeError("handshake"),
            config.StorageError("storage"),
            config.StorageValidationError("storage_val"),
            config.PromptError("arg"),
            config.InvalidOperation("op"),
            config.CommandError("cmd"),
            config.CommandValidationError("val"),
            config.ParserError("parse"),
            config.RouterError("route"),
            config.DuplicateRouteError("dup"),
            config.ImplantError("imp"),
            config.ImplantNotFoundError("imp_not_found"),
            config.ImplantValidationError("imp_val"),
            config.TransportError("tx"),
            config.TransportNotFoundError("tx_not_found"),
            config.TransportValidationError("tx_val"),
            config.LauncherDeliveryError("launcher_delivery"),
        ],
    )
    def test_catch_all__all_concrete_exceptions__caught_by_declusor_exception(self, exc_instance: config.DeclusorException) -> None:
        """Verify that every concrete domain exception is caught by except DeclusorException."""

        with pytest.raises(config.DeclusorException) as exc_info:
            raise exc_instance

        assert exc_info.value is exc_instance


class TestPackageExceptionExports:
    """Tests validating exception re-exports across public domain packages."""

    def test_package_exports__domain_packages__reexport_identical_exception_classes(self) -> None:
        """Verify domain packages re-export identical exception classes from config."""

        assert command.CommandError is config.CommandError
        assert command.CommandValidationError is config.CommandValidationError
        assert command.InvalidOperation is config.InvalidOperation

        assert core.DuplicateRouteError is config.DuplicateRouteError
        assert core.LauncherDeliveryError is config.LauncherDeliveryError
        assert core.ParserError is config.ParserError
        assert core.ImplantError is config.ImplantError
        assert core.ImplantNotFoundError is config.ImplantNotFoundError
        assert core.ImplantValidationError is config.ImplantValidationError
        assert core.TransportError is config.TransportError
        assert core.TransportNotFoundError is config.TransportNotFoundError
        assert core.TransportValidationError is config.TransportValidationError
        assert core.RouterError is config.RouterError

        assert presentation.PromptError is config.PromptError

        assert contract.ConnectionError is config.ConnectionError
        assert contract.ConnectionClosed is config.ConnectionClosed
        assert contract.ConnectionTimeoutError is config.ConnectionTimeoutError
        assert contract.ConnectionHandshakeError is config.ConnectionHandshakeError
        assert contract.InvalidOperation is config.InvalidOperation
