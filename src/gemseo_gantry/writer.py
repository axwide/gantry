"""Where generation puts its files: on disk, or nowhere for a dry run.

Generators render every file the same way and hand it to a writer, so a dry run
goes through the same rendering, checks and skip decisions as a real run. Only
the last step, touching the disk, differs.
"""

from __future__ import annotations

import errno
import os
import shutil
from pathlib import Path
from typing import Protocol

from gemseo_gantry.artifacts import ArtifactStatus


class Writer(Protocol):
    """Creates the directories and files that generation produces."""

    def make_dir(self, path: Path) -> None:
        """Create a directory and its parents, if they don't exist yet."""
        ...

    def replace_dir(self, path: Path) -> None:
        """Delete a directory with everything in it, then create it empty."""
        ...

    def write(self, path: Path, content: str) -> None:
        """Write a file, overwriting it if it exists."""
        ...

    def write_new(self, path: Path, content: str) -> ArtifactStatus:
        """Write a file only if it doesn't exist yet.

        Returns:
            ``WRITTEN``, or ``SKIPPED`` when the file already existed and was left
            alone.
        """
        ...


class DiskWriter:
    """Writes to disk."""

    def make_dir(self, path: Path) -> None:
        """Create a directory and its parents, if they don't exist yet."""
        path.mkdir(parents=True, exist_ok=True)

    def replace_dir(self, path: Path) -> None:
        """Delete a directory with everything in it, then create it empty."""
        if path.exists():
            shutil.rmtree(path)
        path.mkdir()

    def write(self, path: Path, content: str) -> None:
        """Write a file, overwriting it if it exists."""
        path.write_text(content, encoding="utf-8")

    def write_new(self, path: Path, content: str) -> ArtifactStatus:
        """Write a file only if it doesn't exist yet.

        Opening in exclusive mode makes the check and the write one step, so an
        existing file is never truncated.

        Returns:
            ``WRITTEN``, or ``SKIPPED`` when the file already existed and was left
            alone.
        """
        try:
            with path.open("x", encoding="utf-8") as f:
                f.write(content)
        except FileExistsError:
            return ArtifactStatus.SKIPPED
        return ArtifactStatus.WRITTEN


class DryRunWriter:
    """Reports what :class:`DiskWriter` would do, and changes nothing.

    It raises where a real run would fail on a path that's in the way, such as a
    file where a directory has to go. Failures it can't foresee without trying,
    such as a missing write permission, only show up in a real run.
    """

    def make_dir(self, path: Path) -> None:
        """Check that the directory could be created."""
        _check_dir_possible(path)

    def replace_dir(self, path: Path) -> None:
        """Check that the directory could be replaced."""
        if path.is_symlink():
            # shutil.rmtree refuses symlinks, and its error ends up with only the
            # path set.
            raise OSError(None, None, path)
        if path.exists() and not path.is_dir():
            # shutil.rmtree names the path itself, not its string.
            raise _os_error(errno.ENOTDIR, path)
        _check_dir_possible(path.parent)

    def write(self, path: Path, content: str) -> None:
        """Write nothing."""

    def write_new(self, path: Path, content: str) -> ArtifactStatus:
        """Report whether the file would be written or skipped."""
        # Exclusive creation fails on any entry, a dangling symlink included.
        exists = path.exists(follow_symlinks=False)
        return ArtifactStatus.SKIPPED if exists else ArtifactStatus.WRITTEN


def _check_dir_possible(path: Path) -> None:
    """Raise if a file sits on ``path`` or on one of its existing ancestors."""
    for candidate in (path, *path.parents):
        if candidate.exists():
            if not candidate.is_dir():
                # mkdir(parents=True) names the directory it was asked for.
                raise _os_error(
                    errno.EEXIST if candidate == path else errno.ENOTDIR,
                    str(path),
                )
            return


def _os_error(code: int, filename: object) -> OSError:
    """Build the error the real call would raise, so its message matches too.

    ``OSError`` picks the subclass for ``code`` (``FileExistsError``,
    ``NotADirectoryError``).
    """
    return OSError(code, os.strerror(code), filename)
