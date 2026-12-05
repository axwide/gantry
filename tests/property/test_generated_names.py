"""Property: whatever ``validate`` accepts generates consistent code.

Hypothesis builds problem definitions from names made to collide once they're
normalized (``Drag`` next to ``DragBase``, ``Root`` next to ``ConstructRoot``,
a variable ``self``, ...). For every problem that validation accepts, ``build``
and ``scaffold`` must write each file exactly once, and every generated module
must compile and import.

This checks one direction only: validation may be stricter than it needs to be,
but it must never accept a problem that generates broken code.
"""

from __future__ import annotations

import ast
import importlib
import sys
import tempfile
import tomllib
from contextlib import ExitStack
from functools import cache
from itertools import count
from pathlib import Path
from unittest.mock import patch

import pytest
from hypothesis import HealthCheck, event, given, note, settings
from hypothesis import strategies as st
from pydantic import BaseModel

from gemseo_gantry.artifacts import ArtifactStatus
from gemseo_gantry.generator.lib_generator import generate_lib
from gemseo_gantry.generator.scaffold_generator import generate_scaffold
from gemseo_gantry.naming import lib_modules
from gemseo_gantry.parser.toml_data_model import TomlProblemDefinition
from gemseo_gantry.parser.toml_parser import build_problem_definition
from gemseo_gantry.validation import semantic

FIXTURES = Path(__file__).parent.parent / "fixtures"

# Pieces that collide once gantry normalizes and suffixes them: lib suffixes,
# executor prefixes, the variables module, keywords, single letters and digits.
_NAME_PIECES = [
    "drag",
    "Drag",
    "base",
    "Base",
    "io",
    "IO",
    "grammar",
    "construct",
    "Construct",
    "execute",
    "load",
    "variables",
    "class",
    "a",
    "B",
    "3d",
    "2",
    "MDA",
    "Thing",
    "root",
    "formulation",
    "algorithm",
]
# A few plain names, ones that normalize oddly, and every name the generated code
# itself uses (see `_generated_names`) plus pydantic's BaseModel attributes, so
# that a template change that adds a clash shows up here without a list to keep.
_PLAIN_VARIABLE_PIECES = ["x", "y", "out1", "class", "None", "2", "_", "model dump"]
_SEPARATORS = ["", "_", " ", "-"]


def _names(pieces: list[str]) -> st.SearchStrategy[str]:
    piece = st.one_of(
        st.sampled_from(pieces),
        st.text(alphabet="abcXYZ019", min_size=1, max_size=3),
    )
    return st.builds(
        lambda parts, sep: sep.join(parts),
        st.lists(piece, min_size=1, max_size=3),
        st.sampled_from(_SEPARATORS),
    )


def _variable_names() -> st.SearchStrategy[str]:
    """A risky name on its own, or pieces joined like discipline names."""
    return st.deferred(
        lambda: st.one_of(
            st.sampled_from(_variable_pieces()), _names(_variable_pieces())
        )
    )


@st.composite
def problems(draw: st.DrawFn) -> dict:
    """Draw a small, structurally valid problem with collision-prone names.

    Every discipline reads both design variables and writes one output; the first
    output is the objective. Optionally the first discipline sits in a
    sub-scenario of the root.
    """
    discipline_names = draw(
        st.lists(_names(_NAME_PIECES), min_size=1, max_size=3, unique=True)
    )
    root, sub = draw(
        st.lists(_names(_NAME_PIECES), min_size=2, max_size=2, unique=True)
    )
    # Two design variables, so that each input class has a field after the
    # first one (a clash can hide in the first field alone).
    n_variables = len(discipline_names) + 2
    design_vars = draw(
        st.lists(
            _variable_names(),
            min_size=n_variables,
            max_size=n_variables,
            unique=True,
        )
    )
    design_vars, outputs = design_vars[:2], design_vars[2:]
    nested = draw(st.booleans()) and len(discipline_names) > 1

    variables = [
        *(
            {
                "name": design_var,
                "data_type": "float",
                "dimension": 1,
                "lower_bound": 0.0,
                "upper_bound": 1.0,
                "default_value": 0.5,
            }
            for design_var in design_vars
        ),
        *({"name": out, "data_type": "float", "dimension": 1} for out in outputs),
    ]
    disciplines = {
        name: {"inputs": design_vars, "outputs": [out]}
        for name, out in zip(discipline_names, outputs, strict=True)
    }
    scenario = {"design_variables": design_vars, "objective": {"variable": outputs[0]}}
    if nested:
        scenarios = {
            root: {**scenario, "disciplines": [sub, *discipline_names[1:]]},
            sub: {**scenario, "disciplines": [discipline_names[0]]},
        }
    else:
        scenarios = {root: {**scenario, "disciplines": discipline_names}}
    return {"disciplines": disciplines, "variables": variables, "scenarios": scenarios}


def _generate(problem, project: Path, import_root: Path):
    """Run ``build`` and ``scaffold`` into ``project``, without formatting."""
    with ExitStack() as stack:
        # ruff formatting costs a subprocess per file and doesn't change what's
        # defined, so skip it to afford many examples.
        for module in ("lib_generator", "scaffold_generator"):
            stack.enter_context(
                patch(
                    f"gemseo_gantry.generator.{module}._format_code",
                    lambda code, *_: code,
                )
            )
        lib_artifacts = generate_lib(problem, project)
        scaffold_artifacts = generate_scaffold(
            problem,
            disciplines_into=project / "disciplines",
            lib_dir=project / "lib",
            executor_into=project,
            import_root=import_root,
            runnable=True,
        )
    return lib_artifacts, scaffold_artifacts


@cache
def _generated_names() -> list[str]:
    """Every name the code generated for the Sobieski fixture binds or reads."""
    raw = tomllib.loads((FIXTURES / "sobieski.toml").read_text(encoding="utf-8"))
    problem = build_problem_definition(TomlProblemDefinition.model_validate(raw))
    names: set[str] = set()
    with tempfile.TemporaryDirectory() as tmp:
        _generate(problem, Path(tmp) / "pkg", Path(tmp))
        for path in Path(tmp).rglob("*.py"):
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if isinstance(node, ast.Name):
                    names.add(node.id)
                elif isinstance(node, ast.arg):
                    names.add(node.arg)
                elif isinstance(node, ast.FunctionDef | ast.ClassDef):
                    names.add(node.name)
                elif isinstance(node, ast.alias):
                    names.add((node.asname or node.name).split(".")[0])
    return sorted(names)


@cache
def _variable_pieces() -> list[str]:
    pydantic_names = [name for name in dir(BaseModel) if not name.startswith("_")]
    pieces = _PLAIN_VARIABLE_PIECES + _generated_names() + pydantic_names
    # Variable names are lowercased, so `Drag` and `drag` are the same piece.
    return sorted({piece.lower() for piece in pieces})


def _accepted(raw: dict):
    """Return the built problem if validation accepts ``raw``, else ``None``."""
    parsed = TomlProblemDefinition.model_validate(raw)
    try:
        errors, _ = semantic.run_all(parsed)
    except NotImplementedError:
        return None
    if errors:
        note(f"rejected: {errors}")
        event("rejected")
        return None
    event("accepted")
    return build_problem_definition(parsed)


def _executor_shadowing(source: str) -> set[str]:
    """Names that the executor's functions assign and also import or define."""
    tree = ast.parse(source)
    module_names: set[str] = set()
    for node in tree.body:
        if isinstance(node, ast.ImportFrom | ast.Import):
            module_names |= {(a.asname or a.name).split(".")[0] for a in node.names}
        elif isinstance(node, ast.FunctionDef):
            module_names.add(node.name)
    local_names = {
        target.id
        for func in tree.body
        if isinstance(func, ast.FunctionDef)
        for node in ast.walk(func)
        if isinstance(node, ast.Assign)
        for target in node.targets
        if isinstance(target, ast.Name)
    }
    return local_names & module_names


_project_ids = count()


# Generated code that warns on import (pydantic's field-name warnings) counts as
# broken too.
@pytest.mark.filterwarnings("error")
@settings(
    max_examples=300,
    deadline=None,
    suppress_health_check=[HealthCheck.too_slow, HealthCheck.filter_too_much],
)
@given(problems())
def test_accepted_problems_generate_consistent_code(raw):
    problem = _accepted(raw)
    if problem is None:
        return
    note(f"disciplines: {[(d.name, d.module) for d in problem.disciplines]}")
    note(f"scenarios: {[(s.name, s.module) for s in problem.scenarios]}")
    note(f"variables: {[v.name for v in problem.variables]}")

    package = f"gantry_prop_{next(_project_ids)}"
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        project = root / package
        lib_artifacts, scaffold_artifacts = _generate(problem, project, root)

        # Each lib module is written once: a clash would overwrite silently.
        expected = {
            f"{m}.py"
            for m, _ in lib_modules(
                [(d.name, d.module) for d in problem.disciplines],
                [(s.name, s.module) for s in problem.scenarios],
            )
        }
        written = {a.path.name for a in lib_artifacts if a.path.suffix == ".py"}
        assert written == expected | {"__init__.py"}
        assert len(expected) == 1 + 3 * len(problem.disciplines) + len(
            problem.scenarios
        )

        # A fresh project has nothing to skip, so a SKIPPED file is a clash.
        skipped = [
            a.path for a in scaffold_artifacts if a.status is ArtifactStatus.SKIPPED
        ]
        assert skipped == []

        for path in project.rglob("*.py"):
            compile(path.read_text(encoding="utf-8"), str(path), "exec")
        for path in project.glob("execute_*.py"):
            assert _executor_shadowing(path.read_text(encoding="utf-8")) == set()

        sys.path.insert(0, str(root))
        try:
            for discipline in problem.disciplines:
                module = importlib.import_module(
                    f"{package}.disciplines.{discipline.module}"
                )
                getattr(module, discipline.name)()
        finally:
            sys.path.remove(str(root))
            for name in [m for m in sys.modules if m.split(".")[0] == package]:
                del sys.modules[name]
