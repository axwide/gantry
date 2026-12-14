from __future__ import annotations

from io import StringIO

from rich.console import Console

from gemseo_gantry.cli._render import emit_human


def _console() -> tuple[Console, StringIO]:
    buf = StringIO()
    return Console(file=buf, force_terminal=False), buf


def test_emit_human_diagram_rich_failure() -> None:
    from gemseo_gantry.cli._result import (
        CliResult,
        Diagnostic,
        DiagnosticCode,
        Invocation,
    )

    console, buf = _console()
    emit_human(
        CliResult(
            invocation=Invocation(command=["diagram", "n2"]),
            success=False,
            errors=[Diagnostic(DiagnosticCode.INTERNAL, "something went wrong")],
        ),
        console,
    )
    assert "something went wrong" in buf.getvalue()


def test_emit_human_diagram_success_lists_files() -> None:
    from gemseo_gantry.cli._result import (
        Artifact,
        ArtifactKind,
        ArtifactStatus,
        CliResult,
        Invocation,
    )

    console, buf = _console()
    emit_human(
        CliResult(
            invocation=Invocation(
                command=["diagram", "n2"], params={"toml": "problem.toml"}
            ),
            success=True,
            artifacts=[
                Artifact(
                    path="diagrams/n2.pdf",
                    kind=ArtifactKind.DIAGRAM,
                    status=ArtifactStatus.WRITTEN,
                )
            ],
        ),
        console,
    )
    out = buf.getvalue()
    assert "Files created" in out
    assert "n2.pdf" in out


def test_emit_human_validate_valid_reads_source() -> None:
    from gemseo_gantry.cli._render import emit_human
    from gemseo_gantry.cli._result import CliResult, Invocation

    console, buf = _console()
    emit_human(
        CliResult(
            invocation=Invocation(
                command=["validate"], params={"toml": "problem.toml"}
            ),
            success=True,
        ),
        console,
    )
    out = buf.getvalue()
    assert "problem.toml is valid" in out


def test_emit_human_validate_file_not_found() -> None:
    from gemseo_gantry.cli._render import emit_human
    from gemseo_gantry.cli._result import (
        CliResult,
        Diagnostic,
        DiagnosticCode,
        Invocation,
    )

    console, buf = _console()
    emit_human(
        CliResult(
            invocation=Invocation(command=["validate"], params={"toml": "ghost.toml"}),
            success=False,
            errors=[
                Diagnostic(DiagnosticCode.TOML_NOT_FOUND, "File not found: ghost.toml")
            ],
        ),
        console,
    )
    out = buf.getvalue()
    assert "File not found: ghost.toml" in out


def test_emit_human_build_success_derives_dir_and_source() -> None:
    from gemseo_gantry.cli._render import emit_human
    from gemseo_gantry.cli._result import (
        Artifact,
        ArtifactKind,
        ArtifactStatus,
        CliResult,
        Invocation,
    )

    console, buf = _console()
    emit_human(
        CliResult(
            invocation=Invocation(command=["build"], params={"toml": "problem.toml"}),
            success=True,
            artifacts=[
                Artifact(
                    path="out/lib/variables.py",
                    kind=ArtifactKind.VARIABLES,
                    status=ArtifactStatus.WRITTEN,
                ),
                Artifact(
                    path="schema/problem.schema.json",
                    kind=ArtifactKind.SCHEMA,
                    status=ArtifactStatus.WRITTEN,
                ),
            ],
        ),
        console,
    )
    out = buf.getvalue()
    assert "lib/ in" in out
    assert "out" in out
    assert "From:" in out
    assert "problem.toml" in out
    assert "variables.py" in out
    assert "problem.schema.json" not in out  # schema excluded from the build panel


def test_emit_human_scaffold_groups_by_status() -> None:
    from gemseo_gantry.cli._render import emit_human
    from gemseo_gantry.cli._result import (
        Artifact,
        ArtifactKind,
        ArtifactStatus,
        CliResult,
        Invocation,
    )

    console, buf = _console()
    emit_human(
        CliResult(
            invocation=Invocation(
                command=["scaffold"], params={"toml": "problem.toml"}
            ),
            success=True,
            artifacts=[
                Artifact(
                    path="disciplines/Drag_scaffold.py",
                    kind=ArtifactKind.DISCIPLINE_SCAFFOLD,
                    status=ArtifactStatus.WRITTEN,
                ),
                Artifact(
                    path="disciplines/Lift_scaffold.py",
                    kind=ArtifactKind.DISCIPLINE_SCAFFOLD,
                    status=ArtifactStatus.SKIPPED,
                ),
            ],
        ),
        console,
    )
    out = buf.getvalue()
    assert "Drag_scaffold.py" in out
    assert "written" in out.lower()
    assert "Lift_scaffold.py" in out
    assert "skipped" in out.lower()


def test_emit_human_init_success_uses_problem_definition_artifact() -> None:
    from gemseo_gantry.cli._render import emit_human
    from gemseo_gantry.cli._result import (
        Artifact,
        ArtifactKind,
        ArtifactStatus,
        CliResult,
        Invocation,
    )

    console, buf = _console()
    emit_human(
        CliResult(
            invocation=Invocation(command=["init"]),
            success=True,
            artifacts=[
                Artifact(
                    path="problem.toml",
                    kind=ArtifactKind.PROBLEM_DEFINITION,
                    status=ArtifactStatus.WRITTEN,
                ),
                Artifact(
                    path="schema/problem.schema.json",
                    kind=ArtifactKind.SCHEMA,
                    status=ArtifactStatus.WRITTEN,
                ),
            ],
        ),
        console,
    )
    out = buf.getvalue()
    assert "Files created" in out
    assert "problem.toml" in out
    assert "gantry build problem.toml" in out


def test_emit_human_schema_success_uses_schema_artifact() -> None:
    from gemseo_gantry.cli._render import emit_human
    from gemseo_gantry.cli._result import (
        Artifact,
        ArtifactKind,
        ArtifactStatus,
        CliResult,
        Invocation,
    )

    console, buf = _console()
    emit_human(
        CliResult(
            invocation=Invocation(command=["schema"]),
            success=True,
            artifacts=[
                Artifact(
                    path="schema/problem.schema.json",
                    kind=ArtifactKind.SCHEMA,
                    status=ArtifactStatus.WRITTEN,
                )
            ],
        ),
        console,
    )
    out = buf.getvalue()
    assert "Files created" in out
    assert "problem.schema.json" in out


def test_emit_human_validate_unsupported_feature() -> None:
    from gemseo_gantry.cli._render import emit_human
    from gemseo_gantry.cli._result import (
        CliResult,
        Diagnostic,
        DiagnosticCode,
        Invocation,
    )

    console, buf = _console()
    emit_human(
        CliResult(
            invocation=Invocation(command=["validate"], params={"toml": "p.toml"}),
            success=False,
            errors=[Diagnostic(DiagnosticCode.UNSUPPORTED, "IDF is not supported")],
        ),
        console,
    )
    out = buf.getvalue()
    assert "Unsupported feature" in out
    assert "IDF is not supported" in out
    assert "p.toml is invalid" in out


def test_human_validation_errors_show_code_and_location() -> None:
    from gemseo_gantry.cli._render import emit_human
    from gemseo_gantry.cli._result import (
        CliResult,
        Diagnostic,
        DiagnosticCode,
        Invocation,
    )

    console, buf = _console()
    emit_human(
        CliResult(
            invocation=Invocation(command=["validate"], params={"toml": "p.toml"}),
            success=False,
            errors=[
                Diagnostic(
                    DiagnosticCode.UNKNOWN_VARIABLE,
                    "Discipline 'd' references unknown variable 'hh'",
                    loc="disciplines.d.inputs[1]",
                ),
                Diagnostic(
                    DiagnosticCode.DUPLICATE_OUTPUT, "Variable 'y' is output twice"
                ),
            ],
        ),
        console,
    )
    out = buf.getvalue()
    assert "unknown_variable at disciplines.d.inputs[1]" in out
    assert "duplicate_output" in out
    assert "duplicate_output at" not in out
