import json as _json
import shutil
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from typer.testing import CliRunner

from gemseo_gantry.cli.init import _TEMPLATE
from gemseo_gantry.cli.main import app
from tests.integration.cli._envelope import assert_valid_envelope

runner = CliRunner()

FIXTURES_TOML = Path(__file__).parent.parent.parent / "fixtures" / "sellar.toml"


def test_diagram_n2_only(tmp_path):
    toml_path = tmp_path / "sellar.toml"
    shutil.copy(FIXTURES_TOML, toml_path)

    result = runner.invoke(
        app, ["diagram", "n2", str(toml_path), "--output-dir", str(tmp_path)]
    )

    assert result.exit_code == 0
    assert (tmp_path / "n2.pdf").exists()
    assert not (tmp_path / "xdsm_sellar.html").exists()


def test_diagram_xdsm_only(tmp_path):
    toml_path = tmp_path / "sellar.toml"
    shutil.copy(FIXTURES_TOML, toml_path)

    result = runner.invoke(
        app, ["diagram", "xdsm", str(toml_path), "--output-dir", str(tmp_path)]
    )

    assert result.exit_code == 0
    assert (tmp_path / "xdsm_sellar.html").exists()
    assert not (tmp_path / "n2.pdf").exists()


def test_diagram_default_output_dir(tmp_path):
    toml_path = tmp_path / "sellar.toml"
    shutil.copy(FIXTURES_TOML, toml_path)

    result = runner.invoke(app, ["diagram", "n2", str(toml_path)])

    assert result.exit_code == 0
    assert (tmp_path / "diagrams" / "n2.pdf").exists()


_WARNING_TOML = (
    '[disciplines.drag]\ninputs = ["h"]\noutputs = ["f"]\n\n'
    '[disciplines.sink]\ninputs = ["f"]\noutputs = []\n\n'
    '[[variables]]\nname = "h"\nunit = "m"\ndata_type = "real"\ndimension = 1\n\n'
    '[[variables]]\nname = "f"\nunit = "-"\ndata_type = "real"\ndimension = 1\n'
)


def test_diagram_n2_surfaces_warnings(tmp_path):
    """gantry diagram must not silently drop validation warnings."""
    toml_path = tmp_path / "problem.toml"
    toml_path.write_text(_WARNING_TOML)

    result = runner.invoke(
        app, ["diagram", "n2", str(toml_path), "--output-dir", str(tmp_path)]
    )

    assert result.exit_code == 0
    assert "Warning" in result.output


def test_diagram_n2_json_includes_warnings(tmp_path):
    toml_path = tmp_path / "problem.toml"
    toml_path.write_text(_WARNING_TOML)

    result = runner.invoke(
        app,
        ["diagram", "n2", str(toml_path), "--output-dir", str(tmp_path), "--json"],
    )

    assert result.exit_code == 0
    data = _json.loads(result.output)
    assert len(data["warnings"]) == 1
    assert "sink" in data["warnings"][0]["message"]
    assert data["invocation"]["params"]["toml"] == toml_path.name


def test_diagram_help_lists_subcommands():
    result = runner.invoke(app, ["diagram", "--help"])

    assert result.exit_code == 0
    assert "n2" in result.output
    assert "xdsm" in result.output


def test_diagram_n2_png_format(tmp_path):
    toml_path = tmp_path / "sellar.toml"
    shutil.copy(FIXTURES_TOML, toml_path)

    result = runner.invoke(
        app,
        [
            "diagram",
            "n2",
            str(toml_path),
            "--format",
            "png",
            "--output-dir",
            str(tmp_path),
        ],
    )

    assert result.exit_code == 0
    assert (tmp_path / "n2.png").exists()
    assert not (tmp_path / "n2.pdf").exists()


def test_diagram_quiet_suppresses_output(tmp_path):
    toml_path = tmp_path / "sellar.toml"
    shutil.copy(FIXTURES_TOML, toml_path)

    result = runner.invoke(
        app,
        ["diagram", "n2", str(toml_path), "--output-dir", str(tmp_path), "--quiet"],
    )

    assert result.exit_code == 0
    assert result.output.strip() == ""


def test_diagram_json_resolve_error(tmp_wd):
    result = runner.invoke(app, ["diagram", "n2", "--json"])
    assert result.exit_code != 0
    data = _json.loads(result.output)
    assert data["success"] is False
    assert data["errors"][0]["code"] == "no_toml_found"


def test_diagram_json_and_quiet_mutually_exclusive(tmp_path):
    toml_path = tmp_path / "sellar.toml"
    shutil.copy(FIXTURES_TOML, toml_path)
    result = runner.invoke(app, ["diagram", "n2", str(toml_path), "--json", "--quiet"])
    assert result.exit_code != 0


def test_diagram_rich_output_is_rich_specific(tmp_path):
    """Rich output contains file paths - definitively not JSON."""
    toml_path = tmp_path / "sellar.toml"
    shutil.copy(FIXTURES_TOML, toml_path)
    result = runner.invoke(app, ["diagram", "n2", str(toml_path)])
    assert result.exit_code == 0
    assert "Files created" in result.output


# -- n2 validation failure (lines 65-67) --------------------------------------


def test_diagram_n2_fails_on_invalid_toml(tmp_path):
    bad = tmp_path / "bad.toml"
    bad.write_text("not valid toml [[[", encoding="utf-8")

    result = runner.invoke(app, ["diagram", "n2", str(bad)])

    assert result.exit_code != 0


# -- xdsm paths ----------------------------------------------------------------


def test_diagram_xdsm_json_and_quiet_mutually_exclusive(tmp_path):
    """--json and --quiet are mutually exclusive for xdsm too (line 114)."""
    toml_path = tmp_path / "sellar.toml"
    shutil.copy(FIXTURES_TOML, toml_path)

    result = runner.invoke(
        app, ["diagram", "xdsm", str(toml_path), "--json", "--quiet"]
    )

    assert result.exit_code != 0


def test_diagram_xdsm_resolve_error(tmp_wd):
    """xdsm command emits an error when no TOML can be resolved (lines 118-120)."""

    result = runner.invoke(app, ["diagram", "xdsm"])

    assert result.exit_code != 0


def test_diagram_xdsm_fails_on_invalid_toml(tmp_path):
    """xdsm validation failure path (lines 124-126)."""
    bad = tmp_path / "bad.toml"
    bad.write_text("not valid toml [[[", encoding="utf-8")

    result = runner.invoke(app, ["diagram", "xdsm", str(bad)])

    assert result.exit_code != 0


def test_diagram_xdsm_no_scenario_error_message(tmp_path):
    """xdsm emits a 'no scenarios' error when problem has no scenarios (lines 137-146)."""
    toml_path = tmp_path / "sellar.toml"
    shutil.copy(FIXTURES_TOML, toml_path)

    from gemseo_gantry.cli._result import ValidateResult
    from gemseo_gantry.model.data_model import Discipline, ProblemDefinition

    problem_no_scenarios = ProblemDefinition(
        disciplines=[Discipline(name="D", module="d", inputs=["x"], outputs=["y"])],
        variables=[],
    )
    fake_result = ValidateResult(
        valid=True, file="sellar.toml", problem=problem_no_scenarios
    )

    with patch("gemseo_gantry.cli.diagram.run_validate", return_value=fake_result):
        result = runner.invoke(
            app,
            ["diagram", "xdsm", str(toml_path), "--output-dir", str(tmp_path)],
        )

    assert result.exit_code != 0
    assert "scenarios" in result.output.lower() or "XDSM" in result.output


_ONE_DISCIPLINE_TOML = (
    '[disciplines.drag]\ninputs = ["h"]\noutputs = ["f"]\n\n'
    '[[variables]]\nname = "h"\nunit = "m"\ndata_type = "real"\ndimension = 1\n\n'
    '[[variables]]\nname = "f"\nunit = "-"\ndata_type = "real"\ndimension = 1\n'
)


def test_diagram_n2_single_discipline_json(tmp_path):
    """N2 with one discipline is a usage error in the envelope, not a traceback."""
    toml_path = tmp_path / "problem.toml"
    toml_path.write_text(_ONE_DISCIPLINE_TOML)

    result = runner.invoke(
        app,
        ["diagram", "n2", str(toml_path), "--output-dir", str(tmp_path), "--json"],
    )

    assert result.exit_code == 1
    data = _json.loads(result.output)
    assert data["success"] is False
    assert data["errors"][0]["code"] == "n2_too_few_disciplines"
    assert "two disciplines" in data["errors"][0]["message"]
    assert not (tmp_path / "n2.pdf").exists()


def test_diagram_n2_single_discipline_human(tmp_path):
    toml_path = tmp_path / "problem.toml"
    toml_path.write_text(_ONE_DISCIPLINE_TOML)

    result = runner.invoke(
        app, ["diagram", "n2", str(toml_path), "--output-dir", str(tmp_path)]
    )

    assert result.exit_code == 1
    assert "two disciplines" in result.output
    assert result.exception is None or isinstance(result.exception, SystemExit)


@pytest.mark.parametrize("command", ["n2", "xdsm"])
def test_diagram_generation_failure_is_internal_error(tmp_path, monkeypatch, command):
    """An unexpected failure while generating still produces a JSON envelope."""
    toml_path = tmp_path / "sellar.toml"
    shutil.copy(FIXTURES_TOML, toml_path)

    def boom(*_args, **_kwargs):
        raise RuntimeError("renderer exploded")

    monkeypatch.setattr(
        "gemseo_gantry.cli.diagram._gantry",
        SimpleNamespace(generate_n2=boom, generate_xdsm=boom),
    )

    result = runner.invoke(
        app,
        ["diagram", command, str(toml_path), "--output-dir", str(tmp_path), "--json"],
    )

    assert result.exit_code == 1
    data = _json.loads(result.output)
    assert data["success"] is False
    assert data["errors"] == [{"code": "internal", "message": "renderer exploded"}]


def _setup(tmp_path):
    (tmp_path / "problem.toml").write_text(
        _TEMPLATE.read_text(encoding="utf-8"), encoding="utf-8"
    )


def test_diagram_n2_json(tmp_wd):
    _setup(tmp_wd)
    result = runner.invoke(app, ["diagram", "n2", "problem.toml", "-j"])
    assert result.exit_code == 0
    data = assert_valid_envelope(result.stdout)
    assert data["invocation"]["command"] == ["diagram", "n2"]
    assert {a["kind"] for a in data["artifacts"]} == {"diagram"}
    assert all(a["status"] == "written" for a in data["artifacts"])


def test_diagram_xdsm_json(tmp_wd):
    _setup(tmp_wd)
    result = runner.invoke(app, ["diagram", "xdsm", "problem.toml", "-j"])
    assert result.exit_code == 0
    data = assert_valid_envelope(result.stdout)
    assert data["invocation"]["command"] == ["diagram", "xdsm"]
    assert data["artifacts"][0]["kind"] == "diagram"
