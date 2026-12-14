"""The ``gantry diagram`` commands."""

from __future__ import annotations

from enum import Enum
from pathlib import Path
from typing import Annotated, Any

import lazy_loader as lazy
import typer
from rich.console import Console

_gantry: Any = lazy.load("gemseo_gantry")

from ._artifacts import rel_to_cwd
from ._command import GantryCommand
from ._common import (
    invocation_from_ctx,
    make_spinner,
    resolve_toml,
    run_validate,
)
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

diagram_app = typer.Typer(no_args_is_help=True)


class N2Format(str, Enum):
    """File formats for the N2 diagram."""

    pdf = "pdf"
    png = "png"
    svg = "svg"


@diagram_app.command("n2", cls=GantryCommand)
def n2_command(
    ctx: typer.Context,
    toml: Annotated[
        Path | None,
        typer.Argument(
            help="Path to problem definition TOML file",
            show_default="auto-detect in cwd",
        ),
    ] = None,
    fmt: Annotated[
        N2Format, typer.Option("--format", help="N2 output format")
    ] = N2Format.pdf,
    output_dir: Annotated[
        Path | None,
        typer.Option(
            "--output-dir",
            help="Output directory",
            show_default="<toml-dir>/diagrams",
        ),
    ] = None,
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
    """Generate N2 diagram from a problem definition TOML.

    Writes n2.html (interactive) alongside the static file selected by --format.
    Requires at least two disciplines.
    """
    toml_path = resolve_toml(toml)

    val_result = run_validate(toml_path)
    if not val_result.valid:
        raise CliFailure(
            *val_result.errors, warnings=val_result.warnings, toml=toml_path.name
        )

    if val_result.problem is None:  # pragma: no cover
        raise RuntimeError("run_validate returned valid=True but problem is None")

    problem = val_result.problem

    if len(problem.disciplines) < 2:
        raise CliFailure(
            Diagnostic(
                DiagnosticCode.N2_TOO_FEW_DISCIPLINES,
                "N2 requested but the TOML defines fewer than two disciplines.",
            ),
            warnings=val_result.warnings,
            toml=toml_path.name,
        )

    out = output_dir if output_dir is not None else toml_path.parent / "diagrams"
    out.mkdir(parents=True, exist_ok=True)

    try:
        with make_spinner(console, "Generating N2…", quiet=quiet, json_mode=json_mode):
            _gantry.generate_n2(problem, out, fmt=fmt.value)
    # Report any failure in the CLI result, so --json always gets an envelope.
    except Exception as exc:  # noqa: BLE001
        raise CliFailure(
            Diagnostic(DiagnosticCode.INTERNAL, str(exc)),
            warnings=val_result.warnings,
            toml=toml_path.name,
        ) from None
    generated_files = [out / f"n2.{fmt.value}", out / "n2.html"]

    if not quiet:
        envelope = CliResult(
            invocation=invocation_from_ctx(ctx, toml=toml_path.name),
            success=True,
            artifacts=[
                Artifact(
                    path=rel_to_cwd(f),
                    kind=ArtifactKind.DIAGRAM,
                    status=ArtifactStatus.WRITTEN,
                )
                for f in generated_files
            ],
            warnings=val_result.warnings,
        )
        if json_mode:
            emit_json(envelope)
        else:
            emit_human(envelope, console)


@diagram_app.command("xdsm", cls=GantryCommand)
def xdsm_command(
    ctx: typer.Context,
    toml: Annotated[
        Path | None,
        typer.Argument(
            help="Path to problem definition TOML file",
            show_default="auto-detect in cwd",
        ),
    ] = None,
    output_dir: Annotated[
        Path | None,
        typer.Option(
            "--output-dir",
            help="Output directory",
            show_default="<toml-dir>/diagrams",
        ),
    ] = None,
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
    """Generate XDSM diagram from a problem definition TOML.

    Writes xdsm_<scenario>.html for each top-level scenario. Requires at least
    one scenario.
    """
    toml_path = resolve_toml(toml)

    val_result = run_validate(toml_path)
    if not val_result.valid:
        raise CliFailure(
            *val_result.errors, warnings=val_result.warnings, toml=toml_path.name
        )

    if val_result.problem is None:  # pragma: no cover
        raise RuntimeError("run_validate returned valid=True but problem is None")

    problem = val_result.problem

    out = output_dir if output_dir is not None else toml_path.parent / "diagrams"
    out.mkdir(parents=True, exist_ok=True)

    if not problem.scenarios:
        raise CliFailure(
            Diagnostic(
                DiagnosticCode.XDSM_NO_SCENARIOS,
                "XDSM requested but no scenarios are defined in the TOML.",
            ),
            warnings=val_result.warnings,
            toml=toml_path.name,
        )

    try:
        with make_spinner(
            console, "Generating XDSM…", quiet=quiet, json_mode=json_mode
        ):
            generated_files = _gantry.generate_xdsm(problem, out)
    # Report any failure in the CLI result, so --json always gets an envelope.
    except Exception as exc:  # noqa: BLE001
        raise CliFailure(
            Diagnostic(DiagnosticCode.INTERNAL, str(exc)),
            warnings=val_result.warnings,
            toml=toml_path.name,
        ) from None

    if not quiet:
        envelope = CliResult(
            invocation=invocation_from_ctx(ctx, toml=toml_path.name),
            success=True,
            artifacts=[
                Artifact(
                    path=rel_to_cwd(f),
                    kind=ArtifactKind.DIAGRAM,
                    status=ArtifactStatus.WRITTEN,
                )
                for f in generated_files
            ],
            warnings=val_result.warnings,
        )
        if json_mode:
            emit_json(envelope)
        else:
            emit_human(envelope, console)
