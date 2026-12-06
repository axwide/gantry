"""Work out how generated code imports the user's files, and how to run it.

Gantry doesn't ask where the project root is. It reads the layout the user
already has: starting from the generated lib package, it walks up through the
folders that have an ``__init__.py``. The first folder without one is the
*import root*, the ``sys.path`` entry that makes lib importable. pytest and mypy
use the same rule to name modules. Every absolute import in the scaffold is
measured from that folder, so the generated code doesn't depend on the directory
gantry was run from.
"""

from __future__ import annotations

import keyword
import os
import shlex
import tomllib
from pathlib import Path


class ImportPathError(ValueError):
    """Raised when a scaffold directory can't be imported from the import root."""


def find_import_root(package_dir: Path) -> Path:
    """Return the import root of a package directory.

    Args:
        package_dir: A directory inside the user's code, typically the
            generated lib package.

    Returns:
        The first directory, going up from ``package_dir`` (itself included),
        that has no ``__init__.py``. Absolute paths throughout.
    """
    directory = Path(package_dir).resolve()
    while (directory / "__init__.py").is_file() and directory.parent != directory:
        directory = directory.parent
    return directory


def dotted_name(path: Path, import_root: Path) -> str:
    """Return the dotted module name of ``path``, measured from ``import_root``.

    Args:
        path: A directory under ``import_root``.
        import_root: The import root, as returned by :func:`find_import_root`.

    Returns:
        The dotted name, e.g. ``"pkg.lib"`` for ``<root>/pkg/lib``, or ``""`` when
        ``path`` is the import root itself.

    Raises:
        ImportPathError: If ``path`` isn't under ``import_root``, or a folder
            between them isn't a valid Python identifier.
    """
    resolved = Path(path).resolve()
    root = Path(import_root).resolve()
    try:
        relative = resolved.relative_to(root)
    except ValueError:
        shown_root = os.path.relpath(root)
        raise ImportPathError(
            f"{path} is outside {shown_root}, so the generated code can't import "
            f"it. {shown_root} is the import root: the first folder above lib "
            "without an __init__.py. Put the scaffold somewhere under it, or add "
            "__init__.py files to make a higher folder part of the package."
        ) from None
    parts = relative.parts
    bad = [p for p in parts if not p.isidentifier() or keyword.iskeyword(p)]
    if bad:
        from slugify import slugify

        suggestions = [slugify(p, separator="_") for p in bad]
        raise ImportPathError(
            f"Folder name(s) {bad!r} between the import root "
            f"{os.path.relpath(root)} and {path} aren't valid Python identifiers, "
            "so they can't be imported. Rename "
            f"them using only letters, digits and underscores (e.g. {suggestions!r})."
        )
    return ".".join(parts)


def _project_dir(start: Path) -> Path | None:
    """Return the folder of the nearest ``pyproject.toml`` at or above ``start``."""
    start = Path(start).resolve()
    for directory in (start, *start.parents):
        if (directory / "pyproject.toml").is_file():
            return directory
    return None


def is_packaged_project(start: Path) -> bool:
    """Tell whether uv installs the project that contains ``start``.

    uv installs a project into its environment when ``tool.uv.package`` is true,
    or, when that's unset, when ``pyproject.toml`` declares a ``[build-system]``.
    An installed project's packages import from any directory.

    Args:
        start: A directory in the project. The nearest ``pyproject.toml`` at or
            above it is read.

    Returns:
        Whether uv installs the project. ``False`` when there's no
        ``pyproject.toml`` or it can't be parsed.
    """
    project = _project_dir(start)
    if project is None:
        return False
    try:
        data = tomllib.loads((project / "pyproject.toml").read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError):
        return False
    package = data.get("tool", {}).get("uv", {}).get("package")
    if isinstance(package, bool):
        return package
    return "build-system" in data


def run_command(script: Path, import_root: Path, cwd: Path) -> str:
    """Return the ``uv run`` command that runs a generated script.

    A script directly in the import root runs by its path, since Python puts the
    script's folder on ``sys.path``. One deeper in the package runs as a module,
    from the import root, unless the installed project puts the import root on
    the path, in which case it imports from anywhere. The command always runs in the environment of the
    project that holds the import root: when uv would find another project from
    ``cwd`` or the script's folder, it names it with ``--project``.

    Args:
        script: The generated ``.py`` file.
        import_root: The import root of the generated code.
        cwd: The directory the command will be typed in.

    Returns:
        A shell command, with paths relative to ``cwd`` where possible and
        quoted for the shell.

    Raises:
        ImportPathError: If the script is outside the import root and the import
            root isn't on the path of an installed project, so its imports of
            lib can't resolve.
    """
    script = Path(script).resolve()
    root = Path(import_root).resolve()
    cwd = Path(cwd).resolve()
    uv_run = f"uv run{_project_option(root, cwd, script)}"
    if not script.is_relative_to(root):
        project = _project_dir(root)
        if (
            project is None
            or not _installs_import_root(root)
            or not script.is_relative_to(project)
        ):
            raise ImportPathError(
                f"{_relative(script, cwd)} is outside the import root "
                f"{_relative(root, cwd)}, which isn't the src/ folder of a project "
                "uv installs, so its imports of lib won't resolve. Move it under "
                "the import root."
            )
        return f"{uv_run} {_quoted(script, cwd)}"
    if script.parent == root:
        return f"{uv_run} {_quoted(script, cwd)}"
    module = f"{dotted_name(script.parent, root)}.{script.stem}"
    if root == cwd or _installs_import_root(root):
        return f"{uv_run} -m {module}"
    root_from_cwd = shlex.quote(Path(os.path.relpath(root, cwd)).as_posix())
    # A subshell, so the user's shell stays where the other commands expect it.
    return f"(cd {root_from_cwd} && uv run -m {module})"


def _installs_import_root(root: Path) -> bool:
    """Whether installing the project puts the import root on ``sys.path``.

    A build backend installs one module root, not every folder of the project.
    uv_build and hatchling both default to ``src/`` and put that folder on the
    path, so only an import root at ``<project>/src`` counts. Anywhere else gets
    the command that works without the install.
    """
    project = _project_dir(root)
    return project is not None and root == project / "src" and is_packaged_project(root)


def script_command(script: Path, import_root: Path, cwd: Path) -> str:
    """Return the ``uv run`` command for a script that imports none of lib.

    Args:
        script: The generated ``.py`` file, such as a post-processing script.
        import_root: The import root of the generated code, whose project
            provides the environment.
        cwd: The directory the command will be typed in.

    Returns:
        A shell command that runs the script by its path.
    """
    cwd = Path(cwd).resolve()
    script = Path(script).resolve()
    option = _project_option(Path(import_root).resolve(), cwd, script)
    return f"uv run{option} {_quoted(script, cwd)}"


def _project_option(root: Path, cwd: Path, script: Path | None = None) -> str:
    """Return `` --project <dir>`` unless uv would find ``root``'s project anyway.

    uv looks for the nearest ``pyproject.toml`` above ``cwd``, so a nested
    project there, or around the script, could win. The option is left out only
    when both lead to ``root``'s project.
    """
    project = _project_dir(root)
    if project is None:
        return ""
    found = {_project_dir(cwd)}
    if script is not None:
        found.add(_project_dir(script.parent))
    if found == {project}:
        return ""
    return f" --project {_quoted(project, cwd)}"


def _quoted(path: Path, cwd: Path) -> str:
    """Return ``path`` relative to ``cwd`` where possible, quoted for the shell."""
    return shlex.quote(_relative(path, cwd))


def _relative(path: Path, cwd: Path) -> str:
    """Return ``path`` relative to ``cwd`` when it's below it, else absolute."""
    try:
        return path.relative_to(cwd).as_posix()
    except ValueError:
        return path.as_posix()
