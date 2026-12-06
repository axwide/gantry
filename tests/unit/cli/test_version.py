from __future__ import annotations

from importlib.metadata import version

from typer.testing import CliRunner

from gemseo_gantry.cli.main import app

runner = CliRunner()


def test_version_prints_installed_version_and_exits():
    result = runner.invoke(app, ["--version"])
    assert result.exit_code == 0, result.output
    assert result.output == f"gantry {version('gemseo-gantry')}\n"


def test_version_before_a_subcommand_skips_the_subcommand():
    result = runner.invoke(app, ["--version", "validate"])
    assert result.exit_code == 0, result.output
    assert result.output.startswith("gantry ")
