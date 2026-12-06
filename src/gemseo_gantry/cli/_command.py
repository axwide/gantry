"""The command class every ``gantry`` subcommand runs under."""

from __future__ import annotations

from typing import Any, NoReturn

import typer
from rich.console import Console
from typer.core import TyperCommand
from typer.exceptions import TyperException

from ._common import invocation_from_ctx
from ._render import emit_human, emit_json
from ._result import CliFailure, CliResult, Diagnostic, DiagnosticCode

console = Console()


class GantryCommand(TyperCommand):
    """A Typer command with gantry's shared output-mode checks and failure reporting.

    Before the command runs, rejects ``--json`` combined with ``--quiet``. When
    the command raises :class:`CliFailure`, reports it as a failed
    :class:`CliResult`, as JSON under ``--json`` and as Rich output otherwise
    (``--quiet`` never hides a failure), then exits with status 1. Any other
    unexpected exception is reported the same way, with the ``internal`` code,
    so ``--json`` always gets an envelope.

    Register a command with ``app.command(cls=GantryCommand)``.
    """

    # Typer vendors click privately, so its base Context isn't public API. Making
    # typer.Context the context class lets invoke() name a public type.
    context_class = typer.Context

    def invoke(self, ctx: typer.Context) -> Any:  # pyright: ignore[reportIncompatibleMethodOverride] - see context_class
        """Run the command, reporting a failure instead of raising it.

        Args:
            ctx: The context of this command's invocation.

        Returns:
            Whatever the command callback returns.

        Raises:
            typer.BadParameter: If both ``--json`` and ``--quiet`` are given.
            typer.Exit: With status 1, after reporting a :class:`CliFailure` or an
                unexpected exception.
        """
        json_mode = bool(ctx.params.get("json_mode"))
        if json_mode and ctx.params.get("quiet"):
            raise typer.BadParameter("--json and --quiet are mutually exclusive", ctx)
        try:
            return super().invoke(ctx)
        except CliFailure as failure:
            _report(ctx, failure, json_mode=json_mode)
        # Typer's own exits and usage errors keep their usual handling.
        except (typer.Exit, typer.Abort, TyperException):
            raise
        except Exception as exc:  # noqa: BLE001 - --json always gets an envelope
            failure = CliFailure(Diagnostic(DiagnosticCode.INTERNAL, str(exc)))
            _report(ctx, failure, json_mode=json_mode)


def _report(ctx: typer.Context, failure: CliFailure, *, json_mode: bool) -> NoReturn:
    """Report ``failure`` as a failed :class:`CliResult` and exit with status 1."""
    overrides = {} if failure.toml is None else {"toml": failure.toml}
    result = CliResult(
        invocation=invocation_from_ctx(ctx, **overrides),
        success=False,
        warnings=failure.warnings,
        errors=failure.errors,
    )
    if json_mode:
        emit_json(result)
    else:
        emit_human(result, console)
    raise typer.Exit(code=1) from None
