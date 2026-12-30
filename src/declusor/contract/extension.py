"""Shared abstract base contract for discoverable Declusor extensions."""

from abc import ABC, abstractmethod
from collections.abc import Mapping
from typing import TYPE_CHECKING

from declusor import config

if TYPE_CHECKING:
    from .parser import IArgumentParser, ParsedArguments


class IExtension[T: ParsedArguments](ABC):
    """Common metadata, ABI versioning, and CLI parsing contract for all extensions."""

    contract_api_version: int = config.CONTRACT_API_VERSION
    """Contract API ABI version targeted by this extension."""

    name: str = ""
    """Unique identifier used to select the extension from the command line."""

    description: str = ""
    """Brief human-readable description shown in CLI help."""

    version: str = "1.0.0"
    """Semantic version of the extension."""

    author: str = ""
    """Author or maintainer of the extension."""

    options_type: type[T]
    """The concrete TypedDict class for this extension's parsed options."""

    @classmethod
    @abstractmethod
    def capabilities(cls) -> object:
        """Return the immutable capability descriptor for this extension."""

        raise NotImplementedError

    @classmethod
    @abstractmethod
    def configure_parser(cls, parser: "IArgumentParser", /) -> None:
        """Register extension-specific command-line arguments.

        Args:
            parser: Argument parser that receives the extension-specific options.
        """

        raise NotImplementedError

    @classmethod
    @abstractmethod
    def extract_options(cls, raw: Mapping[str, object], /) -> T:
        """Construct extension-specific typed options from parsed CLI arguments.

        Args:
            raw: Extension-owned argument mapping.

        Returns:
            A fully typed instance of ``T``.
        """

        raise NotImplementedError
