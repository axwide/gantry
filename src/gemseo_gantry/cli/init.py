"""The ``gantry init`` command."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console

from ._artifacts import rel_to_cwd
from ._common import invocation_from_ctx
from ._render import emit_human, emit_json
from ._result import (
    Artifact,
    ArtifactKind,
    ArtifactStatus,
    CliFailure,
    CliResult,
    Diagnostic,
    DiagnosticCode,
)

console = Console()

_TEMPLATE = Path(__file__).parent / "templates" / "problem.toml"


def init(
    ctx: typer.Context,
    path: Annotated[
        Path | None,
        typer.Argument(
            help="Where to write the template", show_default="./problem.toml"
        ),
    ] = None,
    force: Annotated[
        bool, typer.Option("--force", "-f", help="Overwrite existing files")
    ] = False,
    quiet: Annotated[
        bool,
        typer.Option(
            "--quiet", "-q", help="Suppress output on success (conflicts with --json)"
        ),
    ] = False,
    json_mode: Annotated[
        bool,
        typer.Option(
            "--json",
            "-j",
            help="Emit machine-readable JSON to stdout (conflicts with --quiet)",
        ),
    ] = False,
) -> None:
    """Create a problem definition template TOML file."""
    target = path or Path("problem.toml")

    if target.suffix.lower() != ".toml":
        raise CliFailure(
            Diagnostic(
                DiagnosticCode.NOT_A_TOML_FILE,
                f"{target} does not have a .toml extension.",
            )
        )

    if target.exists() and not force:
        raise CliFailure(
            Diagnostic(
                DiagnosticCode.TARGET_EXISTS,
                f"{target} already exists. Use --force to overwrite.",
            )
        )

    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(_TEMPLATE.read_text(encoding="utf-8"), encoding="utf-8")

    from ..schema import write_schema

    schema_path = write_schema(target.parent)

    if not quiet:
        envelope = CliResult(
            invocation=invocation_from_ctx(ctx),
            success=True,
            artifacts=[
                Artifact(
                    path=rel_to_cwd(target),
                    kind=ArtifactKind.PROBLEM_DEFINITION,
                    status=ArtifactStatus.WRITTEN,
                ),
                Artifact(
                    path=rel_to_cwd(schema_path),
                    kind=ArtifactKind.SCHEMA,
                    status=ArtifactStatus.WRITTEN,
                ),
            ],
        )
        if json_mode:
            emit_json(envelope)
        else:
            emit_human(envelope, console)
