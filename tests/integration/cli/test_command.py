"""The shared command class: failure reporting and output-mode checks."""

from __future__ import annotations

import json

import pytest
import typer
from typer.core import TyperGroup
from typer.testing import CliRunner

from gemseo_gantry.cli._command import GantryCommand
from gemseo_gantry.cli.main import app

runner = CliRunner()


def _commands(group: TyperGroup) -> list[object]:
    found: list[object] = []
    for command in group.commands.values():
        if isinstance(command, TyperGroup):
            found += _commands(command)
        else:
            found.append(command)
    return found


def test_every_command_uses_gantry_command():
    root = typer.main.get_group(app)
    assert all(isinstance(c, GantryCommand) for c in _commands(root))


@pytest.mark.parametrize(
    "args",
    [
        ["build"],
        ["scaffold"],
        ["validate"],
        ["diagram", "n2"],
        ["diagram", "xdsm"],
    ],
)
def test_quiet_still_reports_failure(tmp_path, monkeypatch, args):
    monkeypatch.chdir(tmp_path)

    result = runner.invoke(app, [*args, "--quiet"])

    assert result.exit_code == 1
    assert "No problem definition .toml found" in result.output


@pytest.mark.parametrize(
    ("args", "message"),
    [
        (["init", "notes.txt"], "does not have a .toml extension"),
        (["schema"], "already exists"),
    ],
)
def test_quiet_still_reports_failure_without_toml(tmp_path, monkeypatch, args, message):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "schema").mkdir()
    (tmp_path / "schema" / "problem.schema.json").write_text("{}")

    result = runner.invoke(app, [*args, "--quiet"])

    assert result.exit_code == 1
    assert message in " ".join(result.output.split())


def test_validate_quiet_reports_invalid_toml(tmp_path):
    toml = tmp_path / "broken.toml"
    toml.write_text("not = [valid")

    result = runner.invoke(app, ["validate", str(toml), "--quiet"])

    assert result.exit_code == 1
    assert "broken.toml is invalid" in result.output


def test_validate_quiet_hides_a_pass(tmp_path):
    toml = tmp_path / "problem.toml"
    runner.invoke(app, ["init", str(toml), "--quiet"])

    result = runner.invoke(app, ["validate", str(toml), "--quiet"])

    assert result.exit_code == 0
    assert result.output == ""


def test_failure_echoes_resolved_toml(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "problem.toml").write_text("not = [valid")

    result = runner.invoke(app, ["build", "--json"])

    assert result.exit_code == 1
    data = json.loads(result.output)
    assert data["invocation"]["params"]["toml"] == "problem.toml"
    assert [e["code"] for e in data["errors"]] == ["toml_syntax"]


def test_unexpected_error_still_gets_an_envelope(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "afile").write_text("")

    result = runner.invoke(app, ["init", "afile/problem.toml", "--json"])

    assert result.exit_code == 1
    data = json.loads(result.stdout)
    assert [e["code"] for e in data["errors"]] == ["internal"]
