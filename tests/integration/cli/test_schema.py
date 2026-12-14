from typer.testing import CliRunner

from gemseo_gantry.cli.main import app
from tests.integration.cli._envelope import assert_valid_envelope

runner = CliRunner()


def test_schema_writes_file_under_dir(tmp_path):
    result = runner.invoke(app, ["schema", str(tmp_path)])
    assert result.exit_code == 0
    written = tmp_path / "schema" / "problem.schema.json"
    assert written.exists()
    import json

    json.loads(written.read_text(encoding="utf-8"))


def test_schema_default_path_is_cwd(tmp_wd):
    result = runner.invoke(app, ["schema"])
    assert result.exit_code == 0
    assert (tmp_wd / "schema" / "problem.schema.json").exists()


def test_schema_refuses_overwrite_without_force(tmp_path):
    target = tmp_path / "schema" / "problem.schema.json"
    target.parent.mkdir(parents=True)
    target.write_text("OLD", encoding="utf-8")
    result = runner.invoke(app, ["schema", str(tmp_path)])
    assert result.exit_code == 1
    assert target.read_text(encoding="utf-8") == "OLD"


def test_schema_force_overwrites(tmp_path):
    target = tmp_path / "schema" / "problem.schema.json"
    target.parent.mkdir(parents=True)
    target.write_text("OLD", encoding="utf-8")
    result = runner.invoke(app, ["schema", str(tmp_path), "--force"])
    assert result.exit_code == 0
    assert target.read_text(encoding="utf-8") != "OLD"


def test_schema_json_success(tmp_wd):
    result = runner.invoke(app, ["schema", "-j"])
    assert result.exit_code == 0
    data = assert_valid_envelope(result.stdout)
    assert data["invocation"]["command"] == ["schema"]
    assert data["success"] is True
    assert data["artifacts"] == [
        {
            "path": "schema/problem.schema.json",
            "kind": "schema",
            "status": "written",
        }
    ]


def test_schema_json_exists_without_force(tmp_wd):
    runner.invoke(app, ["schema"])  # first write
    result = runner.invoke(app, ["schema", "-j"])  # second, no --force
    assert result.exit_code == 1
    data = assert_valid_envelope(result.stdout)
    assert data["success"] is False
    assert data["errors"][0]["code"] == "target_exists"


def test_schema_stdout_option_removed():
    result = runner.invoke(app, ["schema", "--stdout"])
    assert result.exit_code != 0  # unknown option
