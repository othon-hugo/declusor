"""Canonical official route registrations and declarative positional completion policies."""

from types import MappingProxyType

from declusor import config, contract, controller

OFFICIAL_ROUTES: contract.RouteTable = MappingProxyType(
    {
        config.OfficialRoute.LOAD.value: contract.RouteRegistration(
            controller.call_load,
            contract.RouteHelp(
                "Load a module on the remote client.",
                "Usage: load <module>. Loads a module from the configured client module repository (e.g. load discovery/system).",
            ),
            completion_modes=(config.RouteCompletionMode.MODULE_PATH,),
        ),
        config.OfficialRoute.COMMAND.value: contract.RouteRegistration(
            controller.call_command,
            contract.RouteHelp(
                "Run a command on the remote client.",
                'Usage: command "<command line>". Executes the command and streams its output. Quote commands with spaces (e.g. command "ls -la").',
            ),
        ),
        config.OfficialRoute.EVAL.value: contract.RouteRegistration(
            controller.call_eval,
            contract.RouteHelp(
                "Evaluate code in the client runtime.",
                (
                    'Usage: eval "<code>". Executes a code snippet in the remote agent\'s native runtime. '
                    'Quote code with spaces (e.g. eval "print(1 + 1)").'
                ),
            ),
        ),
        config.OfficialRoute.SHELL.value: contract.RouteRegistration(
            controller.call_shell,
            contract.RouteHelp(
                "Start an interactive remote shell.",
                "Usage: shell. Opens an interactive shell over the active client connection (press Ctrl+C or Ctrl+D to return). Takes no arguments.",
            ),
        ),
        config.OfficialRoute.UPLOAD.value: contract.RouteRegistration(
            controller.call_upload,
            contract.RouteHelp(
                "Upload a local file to the remote client.",
                "Usage: upload <filepath> [destination]. Uploads a local file to the remote host (e.g. upload ./tool.sh /tmp/tool.sh).",
            ),
            completion_modes=(config.RouteCompletionMode.HOST_PATH,),
        ),
        config.OfficialRoute.DOWNLOAD.value: contract.RouteRegistration(
            controller.call_download,
            contract.RouteHelp(
                "Download a remote file from the target to the local host.",
                "Usage: download <filepath> [destination]. Downloads a remote file locally (e.g. download /etc/hostname ./).",
            ),
            completion_modes=(config.RouteCompletionMode.NONE, config.RouteCompletionMode.HOST_PATH),
        ),
        config.OfficialRoute.EXECUTE.value: contract.RouteRegistration(
            controller.call_execute,
            contract.RouteHelp(
                "Execute a local script on the remote client.",
                "Usage: execute <filepath>. Sends and executes a local script remotely (e.g. execute ./enum.sh).",
            ),
            completion_modes=(config.RouteCompletionMode.HOST_PATH,),
        ),
        config.OfficialRoute.INFO.value: contract.RouteRegistration(
            controller.call_info,
            contract.RouteHelp(
                "Show active session metadata.",
                "Usage: info. Displays metadata about the active session (implant, transport, state, timeout). Takes no arguments.",
            ),
        ),
    }
)
"""Official routes that implant extensions may reuse or override."""
