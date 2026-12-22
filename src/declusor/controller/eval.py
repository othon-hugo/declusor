"""Native runtime code evaluation controller dispatching to EvaluateCode."""

from declusor import command, contract

from ._parsing import parse_typed_arguments


class EvalArguments(contract.ControllerArguments):
    """Arguments for evaluating native client runtime code."""

    code: str
    """Client runtime code snippet to evaluate remotely."""


def call_eval(
    session: contract.SessionContext,
    req: contract.IControllerRequest[EvalArguments],
) -> contract.ControllerResult:
    """Execute native client runtime code directly on the remote agent.

    Args:
        session: Active session context.
        req: Controller request carrying the code snippet to evaluate.

    Returns:
        Continuation result keeping the interactive session open.
    """

    arguments = parse_typed_arguments(req, EvalArguments)

    dto = command.EvaluateCodeDTO(code=arguments["code"])
    session.execute(command.EvaluateCode(dto))

    return contract.ControllerResult.for_continuation()
