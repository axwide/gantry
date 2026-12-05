"""A dry run reports what a real run would, and leaves the disk alone."""

from pathlib import Path

import pytest

from gemseo_gantry.artifacts import ArtifactStatus
from gemseo_gantry.generator import generate_lib, generate_scaffold


def _tree(root: Path) -> dict[str, str]:
    return {
        p.relative_to(root).as_posix(): p.read_text(encoding="utf-8")
        if p.is_file()
        else "<dir>"
        for p in sorted(root.rglob("*"))
    }


def test_lib_dry_run_matches_a_real_run_and_writes_nothing(problem_def, tmp_path):
    planned = generate_lib(problem_def, tmp_path / "out", dry_run=True)
    assert not (tmp_path / "out").exists()
    assert planned == generate_lib(problem_def, tmp_path / "out")


def test_lib_dry_run_leaves_an_existing_lib_alone(problem_def, tmp_path):
    generate_lib(problem_def, tmp_path)
    (tmp_path / "lib" / "stale.py").write_text("old", encoding="utf-8")
    before = _tree(tmp_path)
    generate_lib(problem_def, tmp_path, dry_run=True)
    assert _tree(tmp_path) == before


def test_lib_dry_run_fails_where_a_real_run_would(problem_def, tmp_path):
    (tmp_path / "lib").write_text("", encoding="utf-8")
    with pytest.raises(NotADirectoryError):
        generate_lib(problem_def, tmp_path, dry_run=True)
    with pytest.raises(NotADirectoryError):
        generate_lib(problem_def, tmp_path)


def _scaffold(problem_def, root: Path, *, dry_run: bool):
    return generate_scaffold(
        problem_def,
        disciplines_into=root / "disciplines",
        lib_dir=root / "lib",
        scripts_dir=root,
        dry_run=dry_run,
    )


def test_scaffold_dry_run_matches_a_real_run_and_writes_nothing(problem_def, tmp_path):
    generate_lib(problem_def, tmp_path)
    first = problem_def.disciplines[0].module
    (tmp_path / "disciplines").mkdir()
    (tmp_path / "disciplines" / f"{first}.py").write_text("mine", encoding="utf-8")
    before = _tree(tmp_path)

    planned = _scaffold(problem_def, tmp_path, dry_run=True)

    assert _tree(tmp_path) == before
    assert {a.status for a in planned} == {
        ArtifactStatus.WRITTEN,
        ArtifactStatus.SKIPPED,
    }
    assert planned == _scaffold(problem_def, tmp_path, dry_run=False)


def test_scaffold_dry_run_without_lib_fails_like_a_real_run(problem_def, tmp_path):
    with pytest.raises(FileNotFoundError):
        _scaffold(problem_def, tmp_path, dry_run=True)
    with pytest.raises(FileNotFoundError):
        _scaffold(problem_def, tmp_path, dry_run=False)
