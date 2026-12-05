import pytest

from gemseo_gantry.artifacts import ArtifactStatus
from gemseo_gantry.writer import DiskWriter, DryRunWriter


@pytest.mark.parametrize("writer", [DiskWriter(), DryRunWriter()], ids=type)
def test_write_new_skips_an_existing_file(writer, tmp_path):
    existing = tmp_path / "existing.py"
    existing.write_text("mine", encoding="utf-8")
    assert writer.write_new(existing, "theirs") is ArtifactStatus.SKIPPED
    assert existing.read_text(encoding="utf-8") == "mine"


@pytest.mark.parametrize("writer", [DiskWriter(), DryRunWriter()], ids=type)
def test_write_new_skips_a_dangling_symlink(writer, tmp_path):
    link = tmp_path / "link.py"
    link.symlink_to(tmp_path / "missing.py")
    assert writer.write_new(link, "theirs") is ArtifactStatus.SKIPPED
    assert not (tmp_path / "missing.py").exists()


def test_dry_run_reports_a_new_file_without_writing_it(tmp_path):
    target = tmp_path / "new" / "file.py"
    writer = DryRunWriter()
    writer.make_dir(target.parent)
    assert writer.write_new(target, "x") is ArtifactStatus.WRITTEN
    writer.write(target, "x")
    writer.replace_dir(tmp_path / "lib")
    assert list(tmp_path.iterdir()) == []


def test_dry_run_leaves_a_replaced_dir_alone(tmp_path):
    lib = tmp_path / "lib"
    lib.mkdir()
    (lib / "keep.py").write_text("", encoding="utf-8")
    DryRunWriter().replace_dir(lib)
    assert (lib / "keep.py").exists()


@pytest.mark.parametrize("writer", [DiskWriter(), DryRunWriter()], ids=type)
def test_make_dir_fails_on_a_file(writer, tmp_path):
    blocker = tmp_path / "blocker"
    blocker.write_text("", encoding="utf-8")
    with pytest.raises(FileExistsError):
        writer.make_dir(blocker)


def _error(call) -> str:
    """The type and message of the ``OSError`` that ``call`` raises."""
    try:
        call()
    except OSError as exc:
        return f"{type(exc).__name__}: {exc}"
    pytest.fail("expected an OSError")


def test_make_dir_under_a_file_fails_the_same_way(tmp_path):
    blocker = tmp_path / "blocker"
    blocker.write_text("", encoding="utf-8")
    target = blocker / "sub" / "dir"
    assert _error(lambda: DryRunWriter().make_dir(target)) == _error(
        lambda: DiskWriter().make_dir(target)
    )


def test_replace_dir_on_a_symlink_fails_the_same_way(tmp_path):
    (tmp_path / "real").mkdir()
    link = tmp_path / "lib"
    link.symlink_to(tmp_path / "real")
    assert _error(lambda: DryRunWriter().replace_dir(link)) == _error(
        lambda: DiskWriter().replace_dir(link)
    )


@pytest.mark.parametrize("writer", [DiskWriter(), DryRunWriter()], ids=type)
def test_replace_dir_fails_on_a_file(writer, tmp_path):
    blocker = tmp_path / "lib"
    blocker.write_text("", encoding="utf-8")
    with pytest.raises(NotADirectoryError):
        writer.replace_dir(blocker)


def test_disk_write_new_creates_a_file_once(tmp_path):
    path = tmp_path / "mine.py"
    assert DiskWriter().write_new(path, "first") is ArtifactStatus.WRITTEN
    assert DiskWriter().write_new(path, "second") is ArtifactStatus.SKIPPED
    assert path.read_text(encoding="utf-8") == "first"
