"""Property: whatever ``validate`` accepts generates consistent code.

Hypothesis builds problem definitions from names made to collide once they're
normalized (``Drag`` next to ``DragBase``, ``Root`` next to ``ConstructRoot``,
a variable ``self``, ...). For every problem that validation accepts, ``build``
and ``scaffold`` must write each file exactly once, and every generated module
must compile. Every module must also import without warnings, except the
post-processing script, which reads a results file at import.

This checks one direction only: validation may be stricter than it needs to be,
but it must never accept a problem that generates broken code.
"""

from __future__ import annotations

import ast
import importlib
import sys
import tempfile
import tomllib
from collections import Counter
from contextlib import ExitStack
from functools import cache
from itertools import count
from pathlib import Path
from unittest.mock import patch

import pytest
from hypothesis import HealthCheck, event, example, given, note, settings
from hypothesis import strategies as st
from pydantic import BaseModel
from slugify import slugify

from gemseo_gantry.artifacts import ArtifactStatus
from gemseo_gantry.generator.lib_generator import generate_lib
from gemseo_gantry.generator.scaffold_generator import generate_scaffold
from gemseo_gantry.naming import lib_modules
from gemseo_gantry.parser.toml_data_model import TomlProblemDefinition
from gemseo_gantry.parser.toml_parser import build_problem_definition
from gemseo_gantry.reserved_names import (
    PYDANTIC_PROTECTED_PREFIXES,
    pydantic_reserved_names,
    template_reserved_names,
)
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


def _can_be_field(name: str) -> bool:
    """Whether ``name`` passes the variable-name rules on its own.

    It must normalize to something that starts with a letter and isn't a name
    the generated classes or pydantic already use.
    """
    slug = slugify(name, separator="_")
    return (
        bool(slug)
        and slug[0].isalpha()
        and slug not in template_reserved_names() | pydantic_reserved_names()
        and not slug.startswith(PYDANTIC_PROTECTED_PREFIXES)
    )


def _variable_names() -> st.SearchStrategy[str]:
    """A risky name on its own, or pieces joined like discipline names."""
    return st.deferred(
        lambda: st.one_of(
            st.sampled_from(_variable_pieces()), _names(_variable_pieces())
        )
    )


def _problem(
    discipline_names: list[str],
    scenario_names: tuple[str, str],
    design_vars: list[str],
    outputs: list[str],
    *,
    nested: bool = False,
) -> dict:
    """Build a problem definition from its names.

    Every discipline reads both design variables and writes one output. When
    ``nested``, the first discipline sits in a sub-scenario (the second scenario
    name) of the root (the first one), and each scenario's objective is the
    output of its first own discipline.
    """
    root, sub = scenario_names
    variables = [
        *(
            {
                "name": design_var,
                "data_type": "real",
                "dimension": 1,
                "lower_bound": 0.0,
                "upper_bound": 1.0,
                "default_value": 0.5,
            }
            for design_var in design_vars
        ),
        *({"name": out, "data_type": "real", "dimension": 1} for out in outputs),
    ]
    disciplines = {
        name: {"inputs": design_vars, "outputs": [out]}
        for name, out in zip(discipline_names, outputs, strict=True)
    }

    def scenario(objective: str, members: list[str]) -> dict:
        return {
            "design_variables": design_vars,
            "objectives": [{"variable": objective}],
            "disciplines": members,
        }

    if nested:
        # A scenario's objective must come from one of its own disciplines.
        scenarios = {
            root: scenario(outputs[1], [sub, *discipline_names[1:]]),
            sub: scenario(outputs[0], [discipline_names[0]]),
        }
    else:
        scenarios = {root: scenario(outputs[0], discipline_names)}
    return {"disciplines": disciplines, "variables": variables, "scenarios": scenarios}


def _with_variable(name: str) -> list[dict]:
    """One-discipline problems with ``name`` as an input and as an output.

    The input comes first, since a field with a default clashes with the
    names the fields after it read, and the output side covers the classes
    whose fields have no default.
    """
    return [
        _problem(["Disc"], ("Root", "Sub"), [name, "x"], ["y"]),
        _problem(["Disc"], ("Root", "Sub"), ["x", "z"], [name]),
    ]


@st.composite
def problems(draw: st.DrawFn) -> dict:
    """Draw a small, structurally valid problem with collision-prone names."""
    discipline_names = draw(
        st.lists(_names(_NAME_PIECES), min_size=1, max_size=3, unique=True)
    )
    root, sub = draw(
        st.lists(_names(_NAME_PIECES), min_size=2, max_size=2, unique=True)
    )
    # Two design variables, so that each input class has a field after the
    # first one (a clash can hide in the first field alone).
    n_variables = len(discipline_names) + 2
    # One bad name rejects the whole problem, and a few variables each drawn
    # from every risky name almost always hold one. So all variables but at
    # most one get a name that passes the variable-name rules (still close to
    # the generated names, like `self_x` or `copy model`), and the wild one can
    # be anything.
    design_vars = draw(
        st.lists(
            _variable_names().filter(_can_be_field),
            min_size=n_variables,
            max_size=n_variables,
            unique=True,
        )
    )
    if draw(st.booleans()):
        wild = draw(_variable_names().filter(lambda name: name not in design_vars))
        design_vars[draw(st.integers(0, n_variables - 1))] = wild
    nested = draw(st.booleans()) and len(discipline_names) > 1
    return _problem(
        discipline_names,
        (root, sub),
        design_vars[:2],
        design_vars[2:],
        nested=nested,
    )


def _generate(problem, project: Path):
    """Run ``build`` and ``scaffold`` into ``project``, without formatting.

    ``project`` is made a package, so scaffold's import root is its parent.
    """
    project.mkdir(parents=True)
    (project / "__init__.py").touch()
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
            scripts_dir=project,
        )
    return lib_artifacts, scaffold_artifacts


@cache
def _generated_names() -> list[str]:
    """Every name the code generated for the Sobieski fixture binds or reads."""
    raw = tomllib.loads((FIXTURES / "sobieski.toml").read_text(encoding="utf-8"))
    problem = build_problem_definition(TomlProblemDefinition.model_validate(raw))
    names: set[str] = set()
    with tempfile.TemporaryDirectory() as tmp:
        _generate(problem, Path(tmp) / "pkg")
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
    errors, _ = semantic.run_all(parsed)
    if errors:
        note(f"rejected: {errors}")
        event("rejected")
        return None
    event("accepted")
    return build_problem_definition(parsed)


def _executor_rebindings(source: str) -> list[str]:
    """Names the executor binds more than once, in one scope or across two.

    A module-level name comes from one import or definition, and a function
    assigns each local once without hiding an import, so every name the
    executor uses means one thing. A local may reuse its own function's name
    (`execute_root` in `execute_root()`), since nothing in there calls it.
    """
    tree = ast.parse(source)
    imported: list[str] = []
    defined: list[str] = []
    for node in tree.body:
        if isinstance(node, ast.ImportFrom | ast.Import):
            imported += [(a.asname or a.name).split(".")[0] for a in node.names]
        elif isinstance(node, ast.FunctionDef):
            defined.append(node.name)
    rebound = [name for name, n in Counter(imported + defined).items() if n > 1]
    for func in tree.body:
        if not isinstance(func, ast.FunctionDef):
            continue
        local_names = Counter(
            target.id
            for node in ast.walk(func)
            if isinstance(node, ast.Assign)
            for target in node.targets
            if isinstance(target, ast.Name)
        )
        rebound += [
            name for name, n in local_names.items() if n > 1 or name in imported
        ]
    return rebound


_project_ids = count()


# Every clash gantry is known to reject, so that each validation rule is tried
# however the search goes. Hypothesis runs these before its own examples.
_KNOWN_CLASHES = [
    # Variables that clash with the generated grammar and IO classes or with
    # pydantic (a BaseModel attribute, a method, its protected prefix alone),
    # that start with a digit, or that become nothing.
    *(
        raw
        for name in (
            "np",
            "str",
            "model_config",
            "copy",
            "model_dump",
            "model dump extra",
            "2",
            "_",
        )
        for raw in _with_variable(name)
    ),
    # Discipline and scenario names that become nothing.
    _problem(["-"], ("Root", "Sub"), ["x", "z"], ["y"]),
    _problem(["Disc"], ("_", "Sub"), ["x", "z"], ["y"]),
    # A scenario named like a discipline.
    _problem(["Drag", "Lift"], ("Root", "Lift"), ["x", "z"], ["y1", "y2"], nested=True),
    # Two variables with one field name.
    _problem(["Disc"], ("Root", "Sub"), ["x a", "x-a"], ["y"]),
    # A scenario module that is also a discipline's base module.
    _problem(
        ["Drag", "Lift"], ("Root", "DragBase"), ["x", "z"], ["y1", "y2"], nested=True
    ),
    # Executor names: a variable that hides a constructor, and one shared name.
    _problem(
        ["Drag", "Lift"],
        ("Root", "ConstructRoot"),
        ["x", "z"],
        ["y1", "y2"],
        nested=True,
    ),
    _problem(
        ["Drag", "Lift"], ("X", "XFormulation"), ["x", "z"], ["y1", "y2"], nested=True
    ),
]


# Names close to a clash that validation accepts and that must generate working
# code: a sub-scenario whose executor variable is named like the executor's own
# function.
_NEAR_CLASHES = [
    _problem(
        ["Drag", "Lift"],
        ("Root", "ExecuteRoot"),
        ["x", "z"],
        ["y1", "y2"],
        nested=True,
    ),
]


@pytest.mark.parametrize("raw", _KNOWN_CLASHES)
def test_known_clashes_are_rejected(raw):
    errors, _ = semantic.run_all(TomlProblemDefinition.model_validate(raw))
    assert errors


@pytest.mark.parametrize("raw", _NEAR_CLASHES)
def test_near_clashes_are_accepted(raw):
    assert semantic.run_all(TomlProblemDefinition.model_validate(raw))[0] == []


def _with_explicit_examples(test):
    for raw in reversed(_KNOWN_CLASHES + _NEAR_CLASHES):
        test = example(raw)(test)
    return test


# Generated code that warns on import (pydantic's field-name warnings) counts as
# broken too. GEMSEO's own docstring warnings don't: they appear when this test is
# the first to import a GEMSEO module, which depends on what ran before it. The last
# filter wins.
@pytest.mark.filterwarnings(
    "error",
    "ignore::docstring_inheritance.DocstringInheritanceWarning",
)
# No seed of our own: Hypothesis's built-in `ci` profile (active when `CI` is
# set) already runs derandomized and prints a `@reproduce_failure` blob, while
# local runs draw fresh examples each time.
@settings(
    max_examples=300,
    deadline=None,
    suppress_health_check=[HealthCheck.too_slow, HealthCheck.filter_too_much],
)
@_with_explicit_examples
@given(problems())
def test_accepted_problems_generate_consistent_code(raw):
    problem = _accepted(raw)
    if problem is None:
        return
    event("nested" if len(problem.scenarios) > 1 else "flat")
    note(f"disciplines: {[(d.name, d.module) for d in problem.disciplines]}")
    note(f"scenarios: {[(s.name, s.module) for s in problem.scenarios]}")
    note(f"variables: {[v.name for v in problem.variables]}")

    package = f"gantry_prop_{next(_project_ids)}"
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        project = root / package
        lib_artifacts, scaffold_artifacts = _generate(problem, project)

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
        # variables.py and design_space.py, then one file per discipline part and
        # per scenario.
        assert len(expected) == 2 + 3 * len(problem.disciplines) + len(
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
            assert _executor_rebindings(path.read_text(encoding="utf-8")) == []

        sys.path.insert(0, str(root))
        try:
            # The post-processing script isn't imported: it reads results at import.
            # The executor only runs under `__main__`.
            for scenario in problem.scenarios:
                importlib.import_module(f"{package}.lib.{scenario.module}")
            for path in project.glob("execute_*.py"):
                importlib.import_module(f"{package}.{path.stem}")
            for discipline in problem.disciplines:
                module = importlib.import_module(
                    f"{package}.disciplines.{discipline.module}"
                )
                getattr(module, discipline.name)()
        finally:
            sys.path.remove(str(root))
            for name in [m for m in sys.modules if m.split(".")[0] == package]:
                del sys.modules[name]
