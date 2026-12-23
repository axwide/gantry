import json

import pytest
from pydantic import ValidationError

from gemseo_gantry import artifacts
from gemseo_gantry.cli import _result
from gemseo_gantry.cli._result import (
    Artifact,
    ArtifactKind,
    ArtifactStatus,
    CliResult,
    Diagnostic,
    DiagnosticCode,
    Invocation,
)


def test_diagnostic_rejects_unknown_code():
    with pytest.raises(ValidationError):
        Diagnostic("bogus", "nope")


def test_cli_result_minimal_dump():
    r = CliResult(invocation=Invocation(command=["validate"]), success=True)
    assert json.loads(r.model_dump_json(exclude_none=True)) == {
        "invocation": {"command": ["validate"], "params": {}},
        "success": True,
        "artifacts": [],
        "warnings": [],
        "errors": [],
        "next_steps": [],
    }


def test_cli_result_invocation_records_path_and_params():
    r = CliResult(
        invocation=Invocation(
            command=["diagram", "n2"], params={"toml": "problem.toml"}
        ),
        success=True,
    )
    d = json.loads(r.model_dump_json(exclude_none=True))
    assert d["invocation"]["command"] == ["diagram", "n2"]
    assert d["invocation"]["params"]["toml"] == "problem.toml"


def test_cli_result_with_artifact_and_diagnostics():
    r = CliResult(
        invocation=Invocation(command=["scaffold"]),
        success=True,
        artifacts=[
            Artifact(
                path="disciplines/Drag_scaffold.py",
                kind=ArtifactKind.DISCIPLINE_SCAFFOLD,
                status=ArtifactStatus.WRITTEN,
            )
        ],
        warnings=[Diagnostic(DiagnosticCode.EQUAL_BOUNDS, "heads up", loc="x")],
    )
    d = json.loads(r.model_dump_json(exclude_none=True))
    assert d["invocation"]["command"] == ["scaffold"]
    assert d["artifacts"] == [
        {
            "path": "disciplines/Drag_scaffold.py",
            "kind": "discipline_scaffold",
            "status": "written",
        }
    ]
    assert d["warnings"] == [
        {"code": "equal_bounds", "message": "heads up", "loc": "x"}
    ]


def test_diagnostic_loc_omitted_when_none_in_envelope():
    r = CliResult(
        invocation=Invocation(command=["build"]),
        success=False,
        errors=[Diagnostic(DiagnosticCode.TARGET_EXISTS, "bad")],
    )
    d = json.loads(r.model_dump_json(exclude_none=True))
    assert d["errors"] == [{"code": "target_exists", "message": "bad"}]
    assert "loc" not in d["errors"][0]


def test_artifact_rejects_unknown_kind():
    with pytest.raises(ValidationError):
        Artifact(path="x", kind="bogus", status="written")


def test_cli_result_forbids_extra_keys():
    with pytest.raises(ValidationError):
        CliResult(invocation=Invocation(command=["build"]), success=True, rogue="nope")


def test_cli_result_schema_generates():
    schema = CliResult.model_json_schema()
    assert schema["additionalProperties"] is False
    assert "invocation" in schema["properties"]


def test_every_diagnostic_code_is_documented():
    from pathlib import Path

    docs = (Path(__file__).parents[3] / "docs" / "cli.md").read_text(encoding="utf-8")
    assert [c for c in DiagnosticCode if f"| `{c}` |" not in docs] == []


def test_cli_result_reexports_the_neutral_enums():
    assert _result.ArtifactKind is artifacts.ArtifactKind
    assert _result.ArtifactStatus is artifacts.ArtifactStatus
