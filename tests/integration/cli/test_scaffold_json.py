from typer.testing import CliRunner

from gemseo_gantry.cli.init import _TEMPLATE
from gemseo_gantry.cli.main import app
from tests.integration.cli._envelope import assert_valid_envelope

runner = CliRunner()


def _setup(tmp_path):
    toml = tmp_path / "problem.toml"
    toml.write_text(_TEMPLATE.read_text(encoding="utf-8"), encoding="utf-8")
    return toml


def test_scaffold_json_success(tmp_wd):
    toml_path = _setup(tmp_wd)
    runner.invoke(app, ["build", "problem.toml"])  # scaffold needs lib/
    result = runner.invoke(app, ["scaffold", "problem.toml", "-j"])
    assert result.exit_code == 0
    data = assert_valid_envelope(result.stdout)
    assert data["invocation"]["command"] == ["scaffold"]
    kinds = {a["kind"] for a in data["artifacts"]}
    assert "discipline_scaffold" in kinds
    assert "executor" in kinds
    assert "postprocessor" in kinds
    # executor and post-processing script for the same scenario are distinct paths, not duplicates
    paths = [a["path"] for a in data["artifacts"]]
    assert len(paths) == len(set(paths))
    assert all(a["status"] in ("written", "skipped") for a in data["artifacts"])
    assert data["invocation"]["params"]["toml"] == toml_path.name


def test_scaffold_json_skipped_on_second_run(tmp_wd):
    _setup(tmp_wd)
    runner.invoke(app, ["build", "problem.toml"])
    runner.invoke(app, ["scaffold", "problem.toml"])  # first write
    result = runner.invoke(app, ["scaffold", "problem.toml", "-j"])  # all skipped
    assert result.exit_code == 0
    data = assert_valid_envelope(result.stdout)
    assert any(a["status"] == "skipped" for a in data["artifacts"])


def test_scaffold_json_without_build_is_usage_error(tmp_wd):
    _setup(tmp_wd)
    result = runner.invoke(app, ["scaffold", "problem.toml", "-j"])
    assert result.exit_code == 1
    data = assert_valid_envelope(result.stdout)
    assert data["success"] is False
    assert [e["code"] for e in data["errors"]] == ["lib_not_found"]
    assert "--lib-dir" in data["errors"][0]["message"]


def _without_dry_run(data: dict) -> dict:
    data["invocation"]["params"].pop("dry-run")
    return data


def test_scaffold_dry_run_reports_the_real_artifacts_and_writes_nothing(tmp_wd):
    _setup(tmp_wd)
    runner.invoke(app, ["build", "problem.toml"])
    before = sorted(tmp_wd.rglob("*"))
    dry = runner.invoke(app, ["scaffold", "problem.toml", "-j", "--dry-run"])
    assert dry.exit_code == 0
    assert sorted(tmp_wd.rglob("*")) == before
    real = runner.invoke(app, ["scaffold", "problem.toml", "-j"])
    assert _without_dry_run(assert_valid_envelope(dry.stdout)) == _without_dry_run(
        assert_valid_envelope(real.stdout)
    )


def test_scaffold_dry_run_without_build_fails_like_a_real_run(tmp_wd):
    _setup(tmp_wd)
    dry = runner.invoke(app, ["scaffold", "problem.toml", "-j", "--dry-run"])
    real = runner.invoke(app, ["scaffold", "problem.toml", "-j"])
    assert dry.exit_code == real.exit_code == 1
    assert (
        assert_valid_envelope(dry.stdout)["errors"]
        == (assert_valid_envelope(real.stdout)["errors"])
    )
