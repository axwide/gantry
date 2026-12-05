import os
from pathlib import Path

import pytest

from gemseo_gantry.generator.import_paths import (
    ImportPathError,
    dotted_name,
    find_import_root,
    is_packaged_project,
    run_command,
    script_command,
)


def _package(*dirs: Path) -> None:
    for d in dirs:
        d.mkdir(parents=True, exist_ok=True)
        (d / "__init__.py").touch()


# -- find_import_root ------------------------------------------------------------


def test_import_root_is_first_folder_without_init(tmp_path):
    _package(tmp_path / "src" / "pkg", tmp_path / "src" / "pkg" / "lib")

    assert find_import_root(tmp_path / "src" / "pkg" / "lib") == tmp_path / "src"


def test_import_root_of_lib_in_plain_folder_is_that_folder(tmp_path):
    _package(tmp_path / "mdo" / "lib")

    assert find_import_root(tmp_path / "mdo" / "lib") == tmp_path / "mdo"


def test_import_root_ignores_the_cwd(tmp_path, monkeypatch):
    _package(tmp_path / "mdo" / "lib")

    lib = tmp_path / "mdo" / "lib"
    for cwd in (tmp_path, tmp_path / "mdo", lib):
        monkeypatch.chdir(cwd)
        assert find_import_root(Path(os.path.relpath(lib))) == tmp_path / "mdo"


def test_import_root_of_folder_without_init_is_itself(tmp_path):
    assert find_import_root(tmp_path) == tmp_path


# -- dotted_name -----------------------------------------------------------------


def test_dotted_name_of_nested_package(tmp_path):
    assert dotted_name(tmp_path / "pkg" / "lib", tmp_path) == "pkg.lib"


def test_dotted_name_rejects_a_folder_with_a_py_suffix(tmp_path):
    with pytest.raises(ImportPathError, match="valid Python identifiers"):
        dotted_name(tmp_path / "disciplines.py", tmp_path)


def test_dotted_name_of_root_is_empty(tmp_path):
    assert dotted_name(tmp_path, tmp_path) == ""


def test_dotted_name_outside_root_explains_the_rule(tmp_path):
    with pytest.raises(ImportPathError, match="first folder above lib without an"):
        dotted_name(tmp_path / "elsewhere", tmp_path / "root")


@pytest.mark.parametrize("bad", ["my-proj", "for"])
def test_dotted_name_rejects_non_identifier_folders(tmp_path, bad):
    with pytest.raises(ImportPathError, match="valid Python identifiers"):
        dotted_name(tmp_path / bad / "lib", tmp_path)


# -- is_packaged_project ---------------------------------------------------------


@pytest.mark.parametrize(
    ("pyproject", "packaged"),
    [
        ('[project]\nname = "x"\n', False),
        ('[build-system]\nrequires = ["uv_build"]\n', True),
        ("[tool.uv]\npackage = true\n", True),
        (
            '[build-system]\nrequires = ["uv_build"]\n[tool.uv]\npackage = false\n',
            False,
        ),
        ("not = [valid", False),
    ],
)
def test_packaged_project_follows_uv(tmp_path, pyproject, packaged):
    (tmp_path / "pyproject.toml").write_text(pyproject, encoding="utf-8")
    (tmp_path / "src").mkdir()

    assert is_packaged_project(tmp_path / "src") is packaged


def test_no_pyproject_is_not_packaged(tmp_path):
    assert is_packaged_project(tmp_path) is False


# -- run_command -----------------------------------------------------------------


def test_script_in_import_root_runs_by_path(tmp_path):
    root = tmp_path / "mdo"

    assert run_command(root / "execute_x.py", root, tmp_path) == (
        "uv run mdo/execute_x.py"
    )


def test_script_in_package_runs_as_module_from_root(tmp_path):
    script = tmp_path / "mdo" / "execute_x.py"

    assert run_command(script, tmp_path, tmp_path) == "uv run -m mdo.execute_x"


def test_script_in_package_cds_to_root_when_run_elsewhere(tmp_path):
    script = tmp_path / "mdo" / "execute_x.py"

    assert run_command(script, tmp_path, tmp_path / "mdo") == (
        "(cd .. && uv run -m mdo.execute_x)"
    )


def test_script_in_packaged_project_runs_as_module_anywhere(tmp_path):
    (tmp_path / "pyproject.toml").write_text("[build-system]\n", encoding="utf-8")
    script = tmp_path / "src" / "pkg" / "execute_x.py"
    script.parent.mkdir(parents=True)

    assert run_command(script, tmp_path / "src", tmp_path) == (
        "uv run -m pkg.execute_x"
    )


def test_script_in_packaged_project_outside_src_cds_to_root(tmp_path):
    # The backend installs src/, not every folder of the project.
    (tmp_path / "pyproject.toml").write_text("[build-system]\n", encoding="utf-8")
    script = tmp_path / "study" / "pkg" / "execute_x.py"
    script.parent.mkdir(parents=True)

    assert run_command(script, tmp_path / "study", tmp_path) == (
        "(cd study && uv run -m pkg.execute_x)"
    )


def test_script_outside_root_fails_when_root_is_not_src(tmp_path):
    (tmp_path / "pyproject.toml").write_text("[build-system]\n", encoding="utf-8")
    script = tmp_path / "scripts" / "execute_x.py"
    script.parent.mkdir()

    with pytest.raises(ImportPathError, match="won't resolve"):
        run_command(script, tmp_path / "study", tmp_path)


def test_script_outside_root_runs_by_path_when_packaged(tmp_path):
    (tmp_path / "pyproject.toml").write_text("[build-system]\n", encoding="utf-8")
    script = tmp_path / "scripts" / "execute_x.py"
    script.parent.mkdir()

    assert run_command(script, tmp_path / "src", tmp_path) == (
        "uv run scripts/execute_x.py"
    )


def test_script_outside_root_fails_when_not_packaged(tmp_path):
    script = tmp_path / "scripts" / "execute_x.py"
    script.parent.mkdir()

    with pytest.raises(ImportPathError, match="won't resolve"):
        run_command(script, tmp_path / "mdo", tmp_path)


def test_run_command_quotes_paths(tmp_path):
    root = tmp_path / "my study"

    assert run_command(root / "execute_x.py", root, tmp_path) == (
        "uv run 'my study/execute_x.py'"
    )


def test_run_command_names_the_project_when_run_outside_it(tmp_path):
    project = tmp_path / "proj"
    (project / "src" / "pkg").mkdir(parents=True)
    (project / "pyproject.toml").write_text("[build-system]\n", encoding="utf-8")
    script = project / "src" / "pkg" / "execute_x.py"

    assert run_command(script, project / "src", tmp_path) == (
        "uv run --project proj -m pkg.execute_x"
    )


def test_script_outside_root_fails_when_only_its_own_project_is_packaged(tmp_path):
    (tmp_path / "pyproject.toml").write_text("[build-system]\n", encoding="utf-8")
    inner = tmp_path / "inner"
    inner.mkdir()
    (inner / "pyproject.toml").write_text('[project]\nname = "x"\n', encoding="utf-8")
    script = tmp_path / "scripts" / "execute_x.py"
    script.parent.mkdir()

    with pytest.raises(ImportPathError, match="won't resolve"):
        run_command(script, inner, tmp_path)


def test_script_command_runs_by_path_in_the_roots_project(tmp_path):
    project = tmp_path / "proj"
    project.mkdir()
    (project / "pyproject.toml").write_text("[project]\n", encoding="utf-8")

    assert script_command(project / "postprocess_x.py", project, tmp_path) == (
        "uv run --project proj proj/postprocess_x.py"
    )
    assert script_command(project / "postprocess_x.py", project, project) == (
        "uv run postprocess_x.py"
    )


def test_run_command_names_the_project_from_a_nested_one(tmp_path):
    (tmp_path / "pyproject.toml").write_text("[build-system]\n", encoding="utf-8")
    nested = tmp_path / "tools"
    nested.mkdir()
    (nested / "pyproject.toml").write_text("[project]\n", encoding="utf-8")
    script = tmp_path / "src" / "pkg" / "execute_x.py"
    script.parent.mkdir(parents=True)

    assert run_command(script, tmp_path / "src", nested) == (
        f"uv run --project {tmp_path.as_posix()} -m pkg.execute_x"
    )


def test_script_command_names_the_project_when_the_script_sits_in_a_nested_one(
    tmp_path,
):
    (tmp_path / "pyproject.toml").write_text("[project]\n", encoding="utf-8")
    nested = tmp_path / "study"
    nested.mkdir()
    (nested / "pyproject.toml").write_text("[project]\n", encoding="utf-8")

    assert script_command(nested / "postprocess_x.py", tmp_path, tmp_path) == (
        "uv run --project . study/postprocess_x.py"
    )
