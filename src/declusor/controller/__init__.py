"""Controller package routing user input to domain commands and presentation views."""

from .clear import (
    ClearArguments,
    call_clear,
)
from .command import (
    CommandArguments,
    call_command,
)
from .download import (
    DownloadArguments,
    call_download,
)
from .eval import (
    EvalArguments,
    call_eval,
)
from .execute import (
    ExecuteArguments,
    call_execute,
)
from .exit import (
    ExitArguments,
    call_exit,
)
from .help import (
    HelpArguments,
    create_help_controller,
)
from .info import (
    InfoArguments,
    call_info,
)
from .load import (
    LoadArguments,
    call_load,
)
from .shell import (
    ShellArguments,
    call_shell,
)
from .upload import (
    UploadArguments,
    call_upload,
)

__all__ = [
    "ClearArguments",
    "CommandArguments",
    "DownloadArguments",
    "EvalArguments",
    "ExecuteArguments",
    "ExitArguments",
    "HelpArguments",
    "InfoArguments",
    "LoadArguments",
    "ShellArguments",
    "UploadArguments",
    "call_clear",
    "call_command",
    "call_download",
    "call_eval",
    "call_execute",
    "call_exit",
    "call_info",
    "call_load",
    "call_shell",
    "call_upload",
    "create_help_controller",
]
