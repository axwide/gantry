import json
import shutil
from pathlib import Path

from typer.testing import CliRunner

from gemseo_gantry.cli.init import _TEMPLATE
from gemseo_gantry.cli.main import app
from tests.integration.cli._envelope import assert_valid_envelope

runner = CliRunner()

FIXTURES_TOML = Path(__file__).parent.parent.parent / "fixtures" / "sellar.toml"


def _setup(tmp_path: Path) -> Path:
    """Copy sellar.toml to tmp_path and pre-build lib/. Returns the toml path."""
    from gemseo_gantry.generator.lib_generator import generate_lib
    from gemseo_gantry.parser.toml_parser import parse_toml

    toml_path = tmp_path / "sellar.toml"
    shutil.copy(FIXTURES_TOML, toml_path)
    generate_lib(parse_toml(toml_path), tmp_path)
    return toml_path


def test_scaffold_default_writes_disciplines_and_executor(tmp_path):
    toml_path = _setup(tmp_path)

    result = runner.invoke(
        app,
        ["scaffold", str(toml_path)],
    )

    assert result.exit_code == 0
    assert (tmp_path / "disciplines").is_dir()
    assert (tmp_path / "execute_sellar.py").exists()
    assert (tmp_path / "postprocess_sellar.py").exists()


def test_scaffold_write_once_skips_existing(tmp_path):
    toml_path = _setup(tmp_path)
    # First call - writes
    runner.invoke(
        app,
        ["scaffold", str(toml_path)],
    )
    stub = tmp_path / "disciplines" / "sellar_1.py"
    original_content = stub.read_text(encoding="utf-8")

    # Second call - should skip
    result = runner.invoke(
        app,
        ["scaffold", str(toml_path)],
    )

    assert result.exit_code == 0
    assert stub.read_text(encoding="utf-8") == original_content
    assert "skipped" in result.output.lower()


def test_scaffold_keeps_edits_and_has_no_force_option(tmp_path):
    toml_path = _setup(tmp_path)
    runner.invoke(
        app,
        ["scaffold", str(toml_path)],
    )
    stub = tmp_path / "disciplines" / "sellar_1.py"
    stub.write_text("# modified", encoding="utf-8")

    result = runner.invoke(
        app,
        ["scaffold", str(toml_path), "--force"],
    )

    assert result.exit_code != 0
    assert stub.read_text(encoding="utf-8") == "# modified"


def test_scaffold_custom_disciplines_dir(tmp_path):
    toml_path = _setup(tmp_path)
    disc_dir = tmp_path / "my_stubs"

    result = runner.invoke(
        app,
        ["scaffold", str(toml_path), "--disciplines-into", str(disc_dir)],
    )

    assert result.exit_code == 0
    assert disc_dir.is_dir()
    # The scripts always go next to the TOML.
    assert (tmp_path / "execute_sellar.py").exists()
    assert (tmp_path / "postprocess_sellar.py").exists()


def test_scaffold_custom_lib_dir(tmp_path):
    toml_path = _setup(tmp_path)
    custom_lib_dir = tmp_path / "custom_lib"
    # generate lib into custom path so scaffold can find it
    from gemseo_gantry.generator.lib_generator import generate_lib
    from gemseo_gantry.parser.toml_parser import parse_toml

    generate_lib(parse_toml(toml_path), custom_lib_dir.parent, lib_name="custom_lib")

    result = runner.invoke(
        app,
        [
            "scaffold",
            str(toml_path),
            "--lib-dir",
            str(custom_lib_dir),
        ],
    )

    assert result.exit_code == 0
    assert (tmp_path / "disciplines").is_dir()


def test_scaffold_quiet_suppresses_output(tmp_path):
    toml_path = _setup(tmp_path)

    result = runner.invoke(
        app,
        ["scaffold", str(toml_path), "--quiet"],
    )

    assert result.exit_code == 0
    assert result.output.strip() == ""


def test_scaffold_fails_on_invalid_toml(tmp_path):
    bad_toml = tmp_path / "bad.toml"
    bad_toml.write_text("not valid toml [[[", encoding="utf-8")

    result = runner.invoke(app, ["scaffold", str(bad_toml)])

    assert result.exit_code != 0


def test_scaffold_json_invalid_toml(tmp_path):
    bad = tmp_path / "bad.toml"
    bad.write_text("[disciplines.drag]\noutputs=['f']\n", encoding="utf-8")
    result = runner.invoke(app, ["scaffold", str(bad), "--json"])
    assert result.exit_code != 0
    data = json.loads(result.output)
    assert data["success"] is False
    assert len(data["errors"]) > 0


def test_scaffold_json_resolve_error(tmp_wd):
    result = runner.invoke(app, ["scaffold", "--json"])
    assert result.exit_code != 0
    data = json.loads(result.output)
    assert data["success"] is False
    assert data["errors"][0]["code"] == "no_toml_found"


def test_scaffold_json_and_quiet_mutually_exclusive(tmp_path):
    toml_path = _setup(tmp_path)
    result = runner.invoke(
        app,
        [
            "scaffold",
            str(toml_path),
            "--json",
            "--quiet",
        ],
    )
    assert result.exit_code != 0


def test_scaffold_rich_output_is_rich_specific(tmp_path):
    """Rich output path contains ✓ - definitively not JSON."""
    toml_path = _setup(tmp_path)
    result = runner.invoke(
        app,
        ["scaffold", str(toml_path)],
    )
    assert result.exit_code == 0
    assert "✓" in result.output or "written" in result.output.lower()


_WARNING_TOML = (
    '[disciplines.drag]\ninputs = ["h"]\noutputs = ["f"]\n\n'
    '[disciplines.sink]\ninputs = ["f"]\noutputs = []\n\n'
    '[[variables]]\nname = "h"\nunit = "m"\ndata_type = "real"\ndimension = 1\n\n'
    '[[variables]]\nname = "f"\nunit = "-"\ndata_type = "real"\ndimension = 1\n'
)


def test_warnings_displayed_before_scaffold_success(tmp_path: Path) -> None:
    """Warnings from validation are shown before the scaffold success panel."""
    from gemseo_gantry.generator.lib_generator import generate_lib
    from gemseo_gantry.parser.toml_parser import parse_toml

    toml = tmp_path / "problem.toml"
    toml.write_text(_WARNING_TOML)
    generate_lib(parse_toml(toml), tmp_path)
    result = runner.invoke(app, ["scaffold", str(toml)])
    assert result.exit_code == 0
    assert "sink" in result.output
    # Warning must appear before the success panel ("✓ problem.toml is valid")
    assert result.output.index("sink") < result.output.index("✓")


def test_scaffold_without_build_fails_with_hint(tmp_path):
    toml_path = tmp_path / "sellar.toml"
    shutil.copy(FIXTURES_TOML, toml_path)

    result = runner.invoke(
        app,
        ["scaffold", str(toml_path)],
    )

    assert result.exit_code == 1
    assert "No generated lib found" in result.output
    assert "gantry build" in result.output
    assert "--lib-dir" in result.output
    assert not (tmp_path / "disciplines").exists()
    assert not (tmp_path / "execute_sellar.py").exists()


def test_scaffold_path_conflict_has_its_code():
    from gemseo_gantry.cli.scaffold import _scaffold_failure_diagnostic
    from gemseo_gantry.generator.scaffold_generator import ScaffoldPathConflictError

    diag = _scaffold_failure_diagnostic(ScaffoldPathConflictError("clash"))
    assert diag.code == "scaffold_path_conflict"
    assert diag.message == "clash"


def test_scaffold_dry_run_says_so_and_writes_nothing(tmp_wd):
    toml_path = _setup(tmp_wd)
    before = sorted(tmp_wd.rglob("*"))

    result = runner.invoke(app, ["scaffold", toml_path.name, "--dry-run"])

    assert result.exit_code == 0
    assert "gantry scaffold (dry run)" in result.output
    assert "Files that would be written" in result.output
    assert sorted(tmp_wd.rglob("*")) == before


# -- import root and next steps ------------------------------------------------


def _setup_in(project: Path, toml_dir: Path) -> Path:
    """Copy sellar.toml to ``toml_dir`` and build lib next to it."""
    from gemseo_gantry.generator.lib_generator import generate_lib
    from gemseo_gantry.parser.toml_parser import parse_toml

    toml_dir.mkdir(parents=True, exist_ok=True)
    toml_path = toml_dir / "sellar.toml"
    shutil.copy(FIXTURES_TOML, toml_path)
    generate_lib(parse_toml(toml_path), toml_dir)
    return toml_path.relative_to(project)


def _scaffold_json(*args: str) -> dict:
    result = runner.invoke(app, ["scaffold", *args, "--json"])
    assert result.exit_code == 0, result.output
    return json.loads(result.output)


def test_scaffold_imports_do_not_depend_on_the_cwd(tmp_wd, monkeypatch):
    toml = _setup_in(tmp_wd, tmp_wd / "mdo")
    _scaffold_json(str(toml))
    from_root = (tmp_wd / "mdo" / "execute_sellar.py").read_text(encoding="utf-8")
    (tmp_wd / "mdo" / "execute_sellar.py").unlink()

    monkeypatch.chdir(tmp_wd / "mdo")
    _scaffold_json("sellar.toml")
    from_mdo = (tmp_wd / "mdo" / "execute_sellar.py").read_text(encoding="utf-8")

    assert from_root == from_mdo
    assert "from lib.sellar import" in from_root


def test_scaffold_writes_no_init_outside_lib(tmp_wd):
    toml = _setup_in(tmp_wd, tmp_wd / "mdo")
    _scaffold_json(str(toml))

    inits = sorted(
        p.relative_to(tmp_wd).as_posix() for p in tmp_wd.rglob("__init__.py")
    )
    assert inits == ["mdo/lib/__init__.py"]


def test_scaffold_next_steps_for_plain_folder(tmp_wd):
    toml = _setup_in(tmp_wd, tmp_wd / "mdo")

    data = _scaffold_json(str(toml))

    assert data["next_steps"] == [
        {
            "description": "Run execute_sellar.py",
            "command": "uv run mdo/execute_sellar.py",
        },
        {
            "description": "Post-process results with postprocess_sellar.py",
            "command": "uv run mdo/postprocess_sellar.py",
        },
    ]


def test_scaffold_next_steps_for_package(tmp_wd):
    (tmp_wd / "mdo").mkdir()
    (tmp_wd / "mdo" / "__init__.py").touch()
    toml = _setup_in(tmp_wd, tmp_wd / "mdo")

    data = _scaffold_json(str(toml))

    assert data["next_steps"][0]["command"] == "uv run -m mdo.execute_sellar"
    assert "from mdo.lib.sellar import" in (
        tmp_wd / "mdo" / "execute_sellar.py"
    ).read_text(encoding="utf-8")


def test_scaffold_next_steps_for_packaged_src_layout(tmp_wd):
    (tmp_wd / "pyproject.toml").write_text(
        '[project]\nname = "pkg"\n[build-system]\nrequires = ["uv_build"]\n',
        encoding="utf-8",
    )
    (tmp_wd / "src" / "pkg").mkdir(parents=True)
    (tmp_wd / "src" / "pkg" / "__init__.py").touch()
    toml = _setup_in(tmp_wd, tmp_wd / "src" / "pkg")

    data = _scaffold_json(str(toml))

    assert data["next_steps"][0]["command"] == "uv run -m pkg.execute_sellar"
    executor = tmp_wd / "src" / "pkg" / "execute_sellar.py"
    assert "from pkg.lib.sellar import" in executor.read_text(encoding="utf-8")


def test_scaffold_warns_when_executor_cannot_import_lib(tmp_wd):
    from gemseo_gantry.generator.lib_generator import generate_lib
    from gemseo_gantry.parser.toml_parser import parse_toml

    # lib's import root is mdo/, and the TOML, with the scripts, sits outside it.
    (tmp_wd / "scripts").mkdir()
    toml = tmp_wd / "scripts" / "sellar.toml"
    shutil.copy(FIXTURES_TOML, toml)
    generate_lib(parse_toml(toml), tmp_wd / "mdo")

    data = _scaffold_json(
        "scripts/sellar.toml",
        "--lib-dir",
        "mdo/lib",
        "--disciplines-into",
        "mdo/disciplines",
    )

    assert [s["command"] for s in data["next_steps"]] == [
        "uv run scripts/postprocess_sellar.py"
    ]
    assert any("won't resolve" in w["message"] for w in data["warnings"])


def test_scaffold_disciplines_outside_import_root_is_a_usage_error(tmp_wd):
    toml = _setup_in(tmp_wd, tmp_wd / "mdo")

    result = runner.invoke(
        app, ["scaffold", str(toml), "--disciplines-into", "disc", "--json"]
    )

    assert result.exit_code == 1
    error = json.loads(result.output)["errors"][0]
    assert error["code"] == "import_path"
    assert "import root" in error["message"]
    assert not (tmp_wd / "disc").exists()


def test_scaffold_human_output_shows_next_steps(tmp_wd):
    toml = _setup_in(tmp_wd, tmp_wd / "mdo")

    result = runner.invoke(app, ["scaffold", str(toml)])

    assert result.exit_code == 0
    assert "Next:" in result.output
    assert "uv run mdo/execute_sellar.py" in result.output


def test_scaffold_has_no_import_root_option(tmp_wd):
    toml = _setup_in(tmp_wd, tmp_wd / "mdo")

    result = runner.invoke(app, ["scaffold", str(toml), "--import-root", "."])

    assert result.exit_code != 0
    assert "No such option" in result.output


def _write_template(tmp_path):
    toml = tmp_path / "problem.toml"
    toml.write_text(_TEMPLATE.read_text(encoding="utf-8"), encoding="utf-8")
    return toml


def test_scaffold_json_success(tmp_wd):
    toml_path = _write_template(tmp_wd)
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
    _write_template(tmp_wd)
    runner.invoke(app, ["build", "problem.toml"])
    runner.invoke(app, ["scaffold", "problem.toml"])  # first write
    result = runner.invoke(app, ["scaffold", "problem.toml", "-j"])  # all skipped
    assert result.exit_code == 0
    data = assert_valid_envelope(result.stdout)
    assert any(a["status"] == "skipped" for a in data["artifacts"])


def test_scaffold_json_without_build_is_usage_error(tmp_wd):
    _write_template(tmp_wd)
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
    _write_template(tmp_wd)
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
    _write_template(tmp_wd)
    dry = runner.invoke(app, ["scaffold", "problem.toml", "-j", "--dry-run"])
    real = runner.invoke(app, ["scaffold", "problem.toml", "-j"])
    assert dry.exit_code == real.exit_code == 1
    assert (
        assert_valid_envelope(dry.stdout)["errors"]
        == (assert_valid_envelope(real.stdout)["errors"])
    )
