"""Fill in a freshly scaffolded project with a solved fixture's physics.

Usage: python fill_in.py SOLVED_DIR PROJECT_DIR

This edits the generated files where a user would, instead of replacing them,
so the stubs and executor that run are the ones gantry generated:

- In each ``disciplines/<Name>_scaffold.py``, the block between the "Start of
  your analysis computation" and "End of your analysis computation" markers,
  and the ``raise NotImplementedError`` after it, become a call to
  ``COMPUTE["<Name>"]`` from the fixture's ``physics.py``.
- In the executor, each placeholder in the fixture's ``fill_in.toml``
  ``[executor.replace]`` table is replaced with its real setting.
- ``physics.py`` and ``check_optimum.py`` are copied next to the executor.

It fails if a marker or placeholder isn't found exactly where it's expected,
so a change to the scaffold templates shows up here instead of being patched
around silently. Standard library only, so it runs in any environment.
"""

import re
import shutil
import sys
import tomllib
from pathlib import Path

_REGION = re.compile(
    r"^(?P<indent>[ \t]*)# -+ Start of your analysis computation -+ #\n"
    r".*?"
    r"^[ \t]*# -+ End of your analysis computation -+ #\n"
    r"\s*^[ \t]*raise NotImplementedError\b[^\n]*\n",
    re.MULTILINE | re.DOTALL,
)


def fill_in_stub(stub: Path) -> None:
    """Replace the stub's computation block with a call into ``physics.py``."""
    name = stub.stem.removesuffix("_scaffold")
    text = stub.read_text()
    matches = list(_REGION.finditer(text))
    if len(matches) != 1:
        sys.exit(f"{stub}: expected one computation block, found {len(matches)}")
    indent = matches[0]["indent"]
    body = (
        f"{indent}from physics import COMPUTE\n\n"
        f'{indent}outputs = {name}Outputs(**COMPUTE["{name}"](inputs))\n'
    )
    stub.write_text(_REGION.sub(lambda _: body, text))


def fill_in_executor(executor: Path, replacements: dict[str, str]) -> None:
    """Swap the executor's placeholder settings for the fixture's real ones."""
    text = executor.read_text()
    for placeholder, setting in replacements.items():
        if placeholder not in text:
            sys.exit(f"{executor}: placeholder {placeholder!r} not found")
        text = text.replace(placeholder, setting)
    executor.write_text(text)


def main(solved: Path, project: Path) -> None:
    """Fill in ``project`` with the physics and settings from ``solved``."""
    stubs = sorted((project / "disciplines").glob("*_scaffold.py"))
    if not stubs:
        sys.exit(f"{project}: no scaffolded disciplines")
    for stub in stubs:
        fill_in_stub(stub)

    executors = list(project.glob("execute_*.py"))
    if len(executors) != 1:
        sys.exit(f"{project}: expected one executor, found {len(executors)}")
    spec = tomllib.loads((solved / "fill_in.toml").read_text())
    fill_in_executor(executors[0], spec["executor"]["replace"])

    for name in ("physics.py", "check_optimum.py"):
        shutil.copy(solved / name, project / name)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(Path(sys.argv[1]), Path(sys.argv[2]))
