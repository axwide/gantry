import pytest

from gemseo_gantry.artifacts import ArtifactStatus
from gemseo_gantry.writer import DiskWriter, DryRunWriter


@pytest.mark.parametrize("writer", [DiskWriter(), DryRunWriter()], ids=type)
def test_write_new_skips_an_existing_file(writer, tmp_path):
    existing = tmp_path / "existing.py"
    existing.write_text("mine", encoding="utf-8")
    assert writer.write_new(existing, "theirs") is ArtifactStatus.SKIPPED
    assert existing.read_text(encoding="utf-8") == "mine"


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


@pytest.mark.parametrize("writer", [DiskWriter(), DryRunWriter()], ids=type)
def test_make_dir_fails_under_a_file(writer, tmp_path):
    blocker = tmp_path / "blocker"
    blocker.write_text("", encoding="utf-8")
    with pytest.raises((FileExistsError, NotADirectoryError)):
        writer.make_dir(blocker / "sub" / "dir")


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
