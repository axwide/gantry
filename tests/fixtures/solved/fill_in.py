"""Fill in a freshly scaffolded project with a solved fixture's physics.

Usage: python fill_in.py SOLVED_DIR PROJECT_DIR

This edits the generated files where a user would, instead of replacing them,
so the stubs and executor that run are the ones gantry generated. It finds the
spots through the scaffold's ``TODO(gantry)`` tags, not the text around them:

- In each ``disciplines/<module>.py``, the block between
  ``# TODO(gantry): begin compute`` and ``# TODO(gantry): end compute`` becomes
  a call to ``COMPUTE["<Class>"]`` from the fixture's ``physics.py``, keyed by
  the discipline class the stub defines. The ``jacobian`` block is left as
  generated: the executor approximates the gradients by finite
  differences, so GEMSEO never calls it.
- In each executor, each assignment under a ``# TODO(gantry)`` line whose
  target is named in the fixture's ``fill_in.toml`` ``[executor]`` table gets
  that table's value instead. A problem with several top-level scenarios has
  an executor for each, and every name must be found in one of them.
- ``physics.py`` is copied next to the executor.

It fails if a tag or a named setting isn't found, so a change to the scaffold
templates shows up here instead of being patched around silently. Standard
library only, so it runs in any environment.
"""

import ast
import re
import shutil
import sys
import tomllib
from pathlib import Path

_TAG = "# TODO(gantry)"
_BLOCK = re.compile(
    r"^(?P<indent>[ \t]*)# TODO\(gantry\): begin (?P<key>\w+)\b[^\n]*\n"
    r".*?"
    r"^[ \t]*# TODO\(gantry\): end (?P=key)\n",
    re.MULTILINE | re.DOTALL,
)


def fill_in_stub(stub: Path) -> None:
    """Replace the stub's ``compute`` block with a call into ``physics.py``.

    The ``jacobian`` block must be there too, but stays as generated.
    """
    text = stub.read_text()
    (name,) = (
        node.name for node in ast.parse(text).body if isinstance(node, ast.ClassDef)
    )
    blocks = {m["key"]: m for m in _BLOCK.finditer(text)}
    if set(blocks) != {"compute", "jacobian"}:
        sys.exit(
            f"{stub}: expected 'compute' and 'jacobian' blocks, found {sorted(blocks)}"
        )
    match = blocks["compute"]
    indent = match["indent"]
    body = (
        f"{indent}from physics import COMPUTE\n\n"
        f'{indent}outputs = {name}Outputs(**COMPUTE["{name}"](inputs))\n'
    )
    stub.write_text(text[: match.start()] + body + text[match.end() :])


def fill_in_executor(executor: Path, settings: dict[str, str]) -> set[str]:
    """Set each tagged assignment named in ``settings`` to its value.

    Returns:
        The names in ``settings`` that this executor assigns.
    """
    text = executor.read_text()
    lines = text.splitlines(keepends=True)
    tagged = {
        node.targets[0].id: node.value
        for node in ast.walk(ast.parse(text))
        if isinstance(node, ast.Assign)
        and isinstance(node.targets[0], ast.Name)
        and lines[node.lineno - 2].strip().startswith(_TAG)
    }
    # Replace from the bottom up so earlier positions stay valid.
    offsets = [0]
    for line in lines:
        offsets.append(offsets[-1] + len(line))
    found = set(settings) & set(tagged)
    for name, value in sorted(
        ((n, tagged[n]) for n in found), key=lambda item: -item[1].lineno
    ):
        start = offsets[value.lineno - 1] + value.col_offset
        end = offsets[value.end_lineno - 1] + value.end_col_offset
        text = text[:start] + settings[name] + text[end:]
    executor.write_text(text)
    return found


def main(solved: Path, project: Path) -> None:
    """Fill in ``project`` with the physics and settings from ``solved``."""
    stubs = sorted(
        path
        for path in (project / "disciplines").glob("*.py")
        if path.name != "__init__.py"
    )
    if not stubs:
        sys.exit(f"{project}: no scaffolded disciplines")
    for stub in stubs:
        fill_in_stub(stub)

    executors = sorted(project.glob("execute_*.py"))
    if not executors:
        sys.exit(f"{project}: no scaffolded executor")
    settings = tomllib.loads((solved / "fill_in.toml").read_text())["executor"]
    found: set[str] = set()
    for executor in executors:
        found |= fill_in_executor(executor, settings)
    missing = sorted(set(settings) - found)
    if missing:
        sys.exit(
            f"{project}: no executor has a tagged assignment to {', '.join(missing)}"
        )

    shutil.copy(solved / "physics.py", project / "physics.py")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(Path(sys.argv[1]), Path(sys.argv[2]))
