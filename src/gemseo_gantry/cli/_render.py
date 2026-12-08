from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path

from rich.console import Console
from rich.markup import escape
from rich.panel import Panel

from ..diagnostics import SEMANTIC_CODES, STRUCTURAL_CODES, VALIDATION_WARNING_CODES
from ._result import (
    ArtifactKind,
    ArtifactStatus,
    CliResult,
    Command,
    Diagnostic,
    DiagnosticCode,
)


def emit_json(result: CliResult) -> None:
    """Print the unified CLI envelope as single-line JSON to stdout."""
    print(result.model_dump_json(exclude_none=True))


def emit_human(result: CliResult, console: Console) -> None:
    """Render the unified CLI envelope as Rich output to the console.

    Mirrors emit_json: a single entry point that branches on the top-level
    command (``invocation.command[0]``), so subcommands of a group share a renderer.
    """
    command = result.invocation.command[0]
    if command == Command.VALIDATE:
        _human_validate(result, console)
    elif command == Command.BUILD:
        _human_build(result, console)
    elif command == Command.SCAFFOLD:
        _human_scaffold(result, console)
    elif command == Command.DIAGRAM:
        _human_diagram(result, console)
    elif command == Command.INIT:
        _human_init(result, console)
    elif command == Command.SCHEMA:
        _human_schema(result, console)
    else:  # pragma: no cover - unknown commands never reach here
        raise ValueError(f"emit_human does not handle {command}")


def _validation_title(code: DiagnosticCode) -> str | None:
    """The panel title for a TOML validation error, or None for any other error."""
    if code is DiagnosticCode.TOML_SYNTAX:
        return "Syntax error"
    if code in STRUCTURAL_CODES:
        return "Structural error"
    if code in SEMANTIC_CODES:
        return "Semantic error"
    if code is DiagnosticCode.UNSUPPORTED:
        return "Unsupported feature"
    return None


def _bullet(diagnostic: Diagnostic) -> str:
    """A diagnostic as a bullet, with its code and location dimmed underneath.

    The code gives users something to search the docs for or quote in a report,
    and the location points at the TOML entry, without competing with the message.
    """
    where = f" at {escape(diagnostic.loc)}" if diagnostic.loc else ""
    return f"• {escape(diagnostic.message)}\n  [dim]{diagnostic.code}{where}[/dim]"


def _render_error_panels(errors: list[Diagnostic], console: Console) -> None:
    """Render failures as red panels (shared failure rendering).

    TOML validation errors share one panel per stage, a bullet each; any other
    error gets a panel of its own.
    """
    by_title: dict[str, list[Diagnostic]] = {}
    for error in errors:
        title = _validation_title(error.code)
        if title is None:
            console.print(
                Panel(
                    f"[red]Error:[/red] {escape(error.message)}\n"
                    f"[dim]{error.code}[/dim]",
                    style="red",
                )
            )
        else:
            by_title.setdefault(title, []).append(error)
    for title, group in by_title.items():
        bullets = "\n".join(_bullet(e) for e in group)
        console.print(Panel(bullets, title=title, border_style="red"))


def _file_lines(paths: Iterable[object]) -> str:
    """Vertical bulleted file listing shared by every success panel."""
    return "\n".join(f"  • {p}" for p in paths)


def _human_validate(result: CliResult, console: Console) -> None:
    render_warnings(result.warnings, console)
    file = str(result.invocation.params.get("toml") or "")
    if result.success:
        console.print(f"[green]✓[/green] {file} is valid")
        return
    if any(e.code is DiagnosticCode.TOML_NOT_FOUND for e in result.errors):
        console.print(f"[red]✗[/red] File not found: {escape(file)}")
        return
    _render_error_panels(result.errors, console)
    if any(_validation_title(e.code) for e in result.errors):
        console.print(f"[red]✗[/red] {file} is invalid")


def _is_dry_run(result: CliResult) -> bool:
    """Whether the command ran with ``--dry-run``."""
    return bool(result.invocation.params.get("dry-run"))


def _title(result: CliResult) -> str:
    """Panel title naming the command, and saying so when nothing was written."""
    title = f"gantry {' '.join(result.invocation.command)}"
    return f"{title} (dry run)" if _is_dry_run(result) else title


def _human_build(result: CliResult, console: Console) -> None:
    if not result.success:
        _render_error_panels(result.errors, console)
        return
    lib_artifacts = [a for a in result.artifacts if a.kind is not ArtifactKind.SCHEMA]
    lib_path = Path(lib_artifacts[0].path).parent if lib_artifacts else Path()
    file_list = _file_lines(Path(a.path).name for a in lib_artifacts)
    source = result.invocation.params.get("toml")
    source_line = f"\n[green]From:[/green] {source}" if source else ""
    created, files = (
        ("Would create", "Files that would be created")
        if _is_dry_run(result)
        else ("Created", "Files created")
    )
    console.print(
        Panel(
            f"[green]{created} {lib_path.name}/ in[/green] {lib_path.parent}"
            f"{source_line}\n\n"
            f"[green]{files}:[/green]\n{file_list}",
            title=_title(result),
            style="green",
        )
    )


def _human_scaffold(result: CliResult, console: Console) -> None:
    if result.errors:
        _render_error_panels(result.errors, console)
        return
    written = [a.path for a in result.artifacts if a.status is ArtifactStatus.WRITTEN]
    skipped = [a.path for a in result.artifacts if a.status is ArtifactStatus.SKIPPED]
    would = "that would be " if _is_dry_run(result) else ""
    lines: list[str] = []
    if written:
        lines.append(f"[green]Files {would}written:[/green]\n{_file_lines(written)}")
    if skipped:
        lines.append(
            f"[yellow]Files {would}skipped:[/yellow]\n"
            f"[yellow]{_file_lines(skipped)}[/yellow]"
        )
    if result.next_steps:
        steps = "\n".join(
            f"  {escape(step.description)}:\n    [bold]{escape(step.command)}[/bold]"
            for step in result.next_steps
        )
        lines.append(f"\n[cyan]Next:[/cyan]\n{steps}")
    console.print(
        Panel(
            "\n".join(lines) if lines else "Nothing to do.",
            title=_title(result),
            style="green",
        )
    )
    # Validation warnings were shown before scaffolding started.
    render_warnings(
        [w for w in result.warnings if w.code not in VALIDATION_WARNING_CODES],
        console,
    )


def _human_diagram(result: CliResult, console: Console) -> None:
    render_warnings(result.warnings, console)
    if not result.success:
        _render_error_panels(result.errors, console)
        return
    file_list = _file_lines(a.path for a in result.artifacts)
    console.print(
        Panel(
            f"[green]Files created:[/green]\n{file_list}",
            title="gantry diagram",
            style="green",
        )
    )


def _human_init(result: CliResult, console: Console) -> None:
    if not result.success:
        _render_error_panels(result.errors, console)
        return
    defn = next(
        a for a in result.artifacts if a.kind is ArtifactKind.PROBLEM_DEFINITION
    )
    created = _file_lines(a.path for a in result.artifacts)
    console.print(
        Panel(
            f"[green]Files created:[/green]\n{created}\n\n"
            f"Next step: [bold]gantry build {defn.path}[/bold]",
            title="gantry init",
            style="green",
        )
    )


def _human_schema(result: CliResult, console: Console) -> None:
    if not result.success:
        _render_error_panels(result.errors, console)
        return
    artifact = next(a for a in result.artifacts if a.kind is ArtifactKind.SCHEMA)
    console.print(
        Panel(
            f"[green]Files created:[/green]\n{_file_lines([artifact.path])}",
            title="gantry schema",
            style="green",
        )
    )


def render_warnings(warnings: list[Diagnostic], console: Console) -> None:
    if not warnings:
        return
    warning_text = "\n".join(_bullet(w) for w in warnings)
    console.print(Panel(warning_text, title="Warnings", border_style="yellow"))
