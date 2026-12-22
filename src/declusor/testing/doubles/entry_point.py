"""Typed entry-point double for extension discovery tests."""

from dataclasses import dataclass


@dataclass(frozen=True)
class DummyEntryPoint[T]:
    """Minimal entry-point test double conforming to ``contract.IEntryPoint``."""

    name: str
    """Entry-point name identifier."""

    target: T | None = None
    """Object returned by ``load()`` when no error is configured."""

    load_error: BaseException | None = None
    """Optional exception raised when ``load()`` is invoked."""

    def load(self) -> T:
        """Return ``target`` or raise ``load_error`` if configured."""

        if self.load_error is not None:
            raise self.load_error

        if self.target is None:
            raise RuntimeError(f"DummyEntryPoint({self.name!r}) has no target configured.")

        return self.target
