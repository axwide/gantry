"""The ``gantry schema`` command."""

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


def schema(
    ctx: typer.Context,
    path: Annotated[
        Path | None,
        typer.Argument(
            help="Directory to write schema/problem.schema.json into",
            show_default="cwd",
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
    """Generate the JSON Schema for problem-definition TOML files.

    Called automatically by `gantry init` and `gantry build`, so run this
    directly only if you want to regenerate just the schema.
    """
    from ..schema import SCHEMA_DIRNAME, SCHEMA_FILENAME, write_schema

    project_dir = path or Path.cwd()
    target = project_dir / SCHEMA_DIRNAME / SCHEMA_FILENAME
    if target.exists() and not force:
        raise CliFailure(
            Diagnostic(
                DiagnosticCode.TARGET_EXISTS,
                f"{target} already exists. Use --force to overwrite.",
            )
        )

    written = write_schema(project_dir)
    if not quiet:
        envelope = CliResult(
            invocation=invocation_from_ctx(ctx),
            success=True,
            artifacts=[
                Artifact(
                    path=rel_to_cwd(written),
                    kind=ArtifactKind.SCHEMA,
                    status=ArtifactStatus.WRITTEN,
                )
            ],
        )
        if json_mode:
            emit_json(envelope)
        else:
            emit_human(envelope, console)
