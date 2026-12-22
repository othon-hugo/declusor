"""Launcher delivery renderer dispatching staged and stageless client scripts to target outputs."""

from typing import Protocol

from declusor import config, contract, util


class _ClipboardCopier(Protocol):
    """Protocol for clipboard copier callables."""

    def __call__(self, text: str, /, *, view: contract.IView | None = None) -> None: ...


class LauncherRenderer:
    """Applies delivery mode and optional shell wrapper to client launchers."""

    def __init__(
        self,
        view: contract.IView,
        /,
        *,
        clipboard_copier: _ClipboardCopier | None = None,
    ) -> None:
        """Create a LauncherRenderer with the specified operator view.

        Args:
            view: Operator view interface handling output presentation.
            clipboard_copier: Optional callable copying payload to clipboard.

        Raises:
            TypeError: If ``view`` is ``None``.
        """

        if view is None:
            raise TypeError("LauncherRenderer: 'view' cannot be None.")

        self._view = view
        self._clipboard_copier: _ClipboardCopier = clipboard_copier if clipboard_copier is not None else util.copy_to_clipboard

    def render(self, delivery: contract.LauncherDelivery, /) -> None:
        """Render and deliver the client launcher according to its envelope.

        Args:
            delivery: Immutable envelope carrying launcher payload and delivery options.

        Raises:
            config.LauncherDeliveryError: If delivering the launcher to a file or clipboard fails.
        """

        if delivery.output_mode is config.LauncherOutputMode.SILENT:
            return

        output = delivery.wrapped_text

        match delivery.output_mode:
            case config.LauncherOutputMode.TERMINAL:
                self._view.write_message(output)
            case config.LauncherOutputMode.FILE:
                if delivery.output_path is None:
                    raise config.LauncherDeliveryError("Destination file path is required when output_mode is FILE.")

                try:
                    util.save_file(delivery.output_path, output.encode("utf-8"), create_parents=True)
                except config.StorageValidationError as error:
                    raise config.LauncherDeliveryError(
                        f"Failed to write client launcher to {delivery.output_path}: {error}",
                        output_path=delivery.output_path,
                    ) from error
            case config.LauncherOutputMode.CLIPBOARD:
                self._clipboard_copier(output, view=self._view)
