"""
Behavioral/structural tests for the code generator.

These tests assert semantic properties of the generated artifacts rather than
text equality, making them robust to formatting and structural refactors.
"""

import dataclasses
import importlib
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from gemseo_gantry.artifacts import ArtifactStatus
from gemseo_gantry.model.data_model import DataType
from tests.conftest import PYRIGHT_SUPPRESS_RULES, run_placeholder_stubs

PROJECT_ROOT = Path(__file__).parent.parent
FIXTURES_DIR = PROJECT_ROOT / "fixtures"


# -- Grammar field names --------------------------------------------------------


def test_grammar_input_field_names(all_problem_defs, temp_generated_dir):
    """Each generated InputGrammar has exactly the discipline's input variable names."""
    from gemseo_gantry.generator.lib_generator import generate_discipline_grammars

    generate_discipline_grammars(all_problem_defs, temp_generated_dir)

    for discipline in all_problem_defs.disciplines:
        if not discipline.inputs:
            continue
        mod = importlib.import_module(f"generated.{discipline.module}_grammar")
        InputGrammar = getattr(mod, f"{discipline.name}InputGrammar")
        assert set(InputGrammar.model_fields) == set(discipline.inputs), (
            f"{discipline.name}InputGrammar field mismatch"
        )


def test_grammar_output_field_names(all_problem_defs, temp_generated_dir):
    """Each generated OutputGrammar has exactly the discipline's output variable names."""
    from gemseo_gantry.generator.lib_generator import generate_discipline_grammars

    generate_discipline_grammars(all_problem_defs, temp_generated_dir)

    for discipline in all_problem_defs.disciplines:
        if not discipline.outputs:
            continue
        mod = importlib.import_module(f"generated.{discipline.module}_grammar")
        OutputGrammar = getattr(mod, f"{discipline.name}OutputGrammar")
        assert set(OutputGrammar.model_fields) == set(discipline.outputs), (
            f"{discipline.name}OutputGrammar field mismatch"
        )


# -- IO module -----------------------------------------------------------------


def test_io_inputs_dataclass_fields(all_problem_defs, temp_generated_dir):
    """Generated Inputs is a dataclass whose fields match the discipline's inputs."""
    from gemseo_gantry.generator.lib_generator import (
        generate_discipline_io,
        generate_variables,
    )

    generate_variables(all_problem_defs, temp_generated_dir)
    generate_discipline_io(all_problem_defs, temp_generated_dir)

    for discipline in all_problem_defs.disciplines:
        if not discipline.inputs:
            continue
        mod = importlib.import_module(f"generated.{discipline.module}_io")
        InputsClass = getattr(mod, f"{discipline.name}Inputs")
        assert dataclasses.is_dataclass(InputsClass), (
            f"{discipline.name}Inputs is not a dataclass"
        )
        assert {f.name for f in dataclasses.fields(InputsClass)} == set(
            discipline.inputs
        ), f"{discipline.name}Inputs field mismatch"


def test_io_outputs_dataclass_fields(all_problem_defs, temp_generated_dir):
    """Generated Outputs is a dataclass whose fields match the discipline's outputs."""
    from gemseo_gantry.generator.lib_generator import (
        generate_discipline_io,
        generate_variables,
    )

    generate_variables(all_problem_defs, temp_generated_dir)
    generate_discipline_io(all_problem_defs, temp_generated_dir)

    for discipline in all_problem_defs.disciplines:
        mod = importlib.import_module(f"generated.{discipline.module}_io")
        OutputsClass = getattr(mod, f"{discipline.name}Outputs")
        assert dataclasses.is_dataclass(OutputsClass), (
            f"{discipline.name}Outputs is not a dataclass"
        )
        assert {f.name for f in dataclasses.fields(OutputsClass)} == set(
            discipline.outputs
        ), f"{discipline.name}Outputs field mismatch"


# -- Variables enum -------------------------------------------------------------


def test_variables_enum_members(all_problem_defs, temp_generated_dir):
    """Generated Var enum values match all variable names from the problem definition."""
    from gemseo_gantry.generator.lib_generator import generate_variables

    generate_variables(all_problem_defs, temp_generated_dir)

    mod = importlib.import_module("generated.variables")
    Var = mod.Var
    expected = {var.name for var in all_problem_defs.variables}
    actual = {member.value for member in Var}
    assert actual == expected, (
        f"Var mismatch - extra: {actual - expected}, missing: {expected - actual}"
    )


# -- Design space -----------------------------------------------------------------


def _generated_design_space(problem, out_dir):
    """Generate the design space module and return a fresh ``ProblemDesignSpace``."""
    from gemseo_gantry.generator.lib_generator import (
        generate_design_space,
        generate_variables,
    )

    generate_variables(problem, out_dir)
    generate_design_space(problem, out_dir)
    return importlib.import_module("generated.design_space").ProblemDesignSpace()


def test_design_space_holds_the_design_variables(all_problem_defs, temp_generated_dir):
    """The generated design space has exactly the problem's design variables."""
    design_space = _generated_design_space(all_problem_defs, temp_generated_dir)

    expected = {var.name for var in all_problem_defs.design_variables}
    assert set(design_space.variables) == expected


def test_array_dimensioned_design_space_builds_in_gemseo(temp_generated_dir):
    """A dimension>1 design variable gets its size, bounds and current value."""
    from gemseo_gantry.parser.toml_parser import parse_toml

    problem = parse_toml(FIXTURES_DIR / "array_dimensioned.toml")
    design_space = _generated_design_space(problem, temp_generated_dir)

    assert design_space.variables["x"].size == 3
    np.testing.assert_array_equal(design_space.get_lower_bounds(["x"]), [0.0, 0.0, 0.0])
    np.testing.assert_array_equal(
        design_space.get_upper_bounds(["x"]), [10.0, 10.0, 10.0]
    )
    np.testing.assert_array_equal(
        design_space.get_current_value(["x"]), [1.0, 2.0, 3.0]
    )


def test_design_space_missing_bounds_are_infinite(temp_generated_dir):
    """A design variable with no bounds is unbounded in GEMSEO."""
    from gemseo_gantry.model.data_model import (
        Discipline,
        ProblemDefinition,
        Variable,
    )

    problem = ProblemDefinition(
        variables=[
            Variable(
                name="x",
                unit="m",
                data_type=DataType.REAL,
                dimension=1,
                default_value=5.0,
                is_design_variable=True,
            ),  # no lower_bound / upper_bound
        ],
        disciplines=[
            Discipline(name="disc1", module="disc1", inputs=["x"], outputs=["y"])
        ],
    )

    ds = _generated_design_space(problem, temp_generated_dir)
    assert ds.get_lower_bounds(["x"]) == np.array([-np.inf])
    assert ds.get_upper_bounds(["x"]) == np.array([np.inf])
    np.testing.assert_array_equal(ds.get_current_value(["x"]), np.array([5.0]))


def test_integer_design_variable_is_an_integer_variable(temp_generated_dir):
    """An integer design variable is added as an integer variable, with int values."""
    from gemseo_gantry.model.data_model import (
        Discipline,
        ProblemDefinition,
        Variable,
    )

    problem = ProblemDefinition(
        variables=[
            Variable(
                name="n",
                data_type=DataType.INTEGER,
                dimension=2,
                lower_bound=1.0,
                upper_bound=[10.0, 20.0],
                default_value=[2.0, 3.0],
                is_design_variable=True,
            ),
        ],
        disciplines=[
            Discipline(name="disc1", module="disc1", inputs=["n"], outputs=["y"])
        ],
    )

    ds = _generated_design_space(problem, temp_generated_dir)
    assert ds.variables["n"].type == "integer"
    current = ds.get_current_value(["n"])
    assert current.dtype.kind == "i"
    np.testing.assert_array_equal(current, [2, 3])
    np.testing.assert_array_equal(ds.get_upper_bounds(["n"]), [10, 20])


def test_discrete_design_variable_takes_only_its_choices(temp_generated_dir):
    from gemseo_gantry.parser.toml_parser import parse_toml

    problem = parse_toml(FIXTURES_DIR / "discrete.toml")
    space = _generated_design_space(problem, temp_generated_dir)
    assert space.variables["thickness"].type == "discrete"
    assert space.variables["thickness"].choices.tolist() == [1.0, 2.0, 2.5, 4.0]
    assert space.get_current_value(["thickness"]).tolist() == [2.0]


@pytest.mark.parametrize("data_type", [DataType.REAL, DataType.INTEGER])
def test_design_space_explicit_infinite_bounds_build(temp_generated_dir, data_type):
    """A TOML -inf/inf bound, scalar or in a list, generates importable code."""
    from gemseo_gantry.model.data_model import (
        Discipline,
        ProblemDefinition,
        Variable,
    )

    problem = ProblemDefinition(
        variables=[
            Variable(
                name="x",
                data_type=data_type,
                dimension=2,
                lower_bound=-np.inf,
                upper_bound=[10.0, np.inf],
                default_value=1.0,
                is_design_variable=True,
            ),
        ],
        disciplines=[
            Discipline(name="disc1", module="disc1", inputs=["x"], outputs=["y"])
        ],
    )

    ds = _generated_design_space(problem, temp_generated_dir)
    np.testing.assert_array_equal(ds.get_lower_bounds(["x"]), [-np.inf, -np.inf])
    np.testing.assert_array_equal(ds.get_upper_bounds(["x"]), [10.0, np.inf])


def test_design_space_multiline_description_stays_a_comment(temp_generated_dir):
    """Every line of a multi-line description is commented, so the module builds."""
    from gemseo_gantry.model.data_model import (
        Discipline,
        ProblemDefinition,
        Variable,
    )

    problem = ProblemDefinition(
        variables=[
            Variable(
                name="x",
                description="First line\n\nthird line",
                data_type=DataType.REAL,
                dimension=1,
                default_value=1.0,
                is_design_variable=True,
            ),
        ],
        disciplines=[
            Discipline(name="disc1", module="disc1", inputs=["x"], outputs=["y"])
        ],
    )

    ds = _generated_design_space(problem, temp_generated_dir)
    assert list(ds.variables) == ["x"]
    source = (temp_generated_dir / "design_space.py").read_text(encoding="utf-8")
    assert "        # First line\n        #\n        # third line\n" in source


# -- Scenario structural --------------------------------------------------------


def test_scenario_structure_and_construct(all_problem_defs, temp_generated_dir):
    """Generated scenario module exposes construct_* + *Disciplines and returns an MDOScenario."""
    if not all_problem_defs.scenarios:
        pytest.skip("fixture has no scenarios")
    scenario_names = {s.name for s in all_problem_defs.scenarios}
    if any(set(s.disciplines) & scenario_names for s in all_problem_defs.scenarios):
        # Nested scenarios reference sub-scenarios (not disciplines) in their
        # discipline list; constructing them is out of scope here.
        pytest.skip("fixture has nested scenarios")

    from gemseo.formulation import MDF_Settings
    from gemseo.scenario import EvaluationScenario, MDOScenario

    from gemseo_gantry.generator.lib_generator import (
        generate_design_space,
        generate_discipline_bases,
        generate_discipline_grammars,
        generate_discipline_io,
        generate_scenario,
        generate_variables,
    )
    from gemseo_gantry.generator.scaffold_generator import generate_disciplines

    generate_variables(all_problem_defs, temp_generated_dir)
    generate_discipline_grammars(all_problem_defs, temp_generated_dir)
    generate_discipline_io(all_problem_defs, temp_generated_dir)
    generate_discipline_bases(all_problem_defs, temp_generated_dir)
    generate_disciplines(all_problem_defs, temp_generated_dir, temp_generated_dir)
    generate_design_space(all_problem_defs, temp_generated_dir)
    generate_scenario(all_problem_defs, temp_generated_dir)

    for scenario in all_problem_defs.scenarios:
        mod = importlib.import_module(f"generated.{scenario.module}")

        construct_fn = getattr(mod, f"construct_{scenario.module}", None)
        assert construct_fn is not None, f"missing construct_{scenario.name}"

        DisciplinesClass: type | None = getattr(
            mod, f"{scenario.name}Disciplines", None
        )
        assert DisciplinesClass is not None, (
            f"missing {scenario.name}Disciplines dataclass"
        )
        assert dataclasses.is_dataclass(DisciplinesClass)

        disc_kwargs = {}
        disciplines = {d.name: d for d in all_problem_defs.disciplines}
        for disc_name in all_problem_defs.plain_discipline_names_of(scenario):
            module = disciplines[disc_name].module
            scaffold_mod = importlib.import_module(f"generated.{module}")
            disc_kwargs[disc_name] = getattr(scaffold_mod, disc_name)()

        result = construct_fn(
            disciplines=DisciplinesClass(**disc_kwargs),
            formulation_settings=MDF_Settings(),
        )
        expected = EvaluationScenario if scenario.is_sampling_only else MDOScenario
        assert type(result) is expected


# -- basedpyright on generated lib and scaffolds ---------------------------------


def test_generated_lib_basedpyright_clean(tmp_path):
    """Every generated lib/ and its scaffolds pass basedpyright.

    The scaffolds are checked alongside the lib because they're the first
    consumers of its API: the discipline stubs unpack GEMSEO's ``input_data`` (a
    ``StrKeyMapping``) into ``<Discipline>Inputs`` and return ``vars()`` of the
    outputs, so a typing problem there shows up in every freshly scaffolded
    discipline. The
    executor and post-processing script call GEMSEO's scenario API directly, so a
    GEMSEO signature change (such as ``set_differentiation_method`` taking an enum
    in GEMSEO 7) shows up there first.

    All fixtures are checked in a *single* basedpyright invocation rather than one
    subprocess per fixture: the type checker's cold start (and the surrounding
    ``uv run``) dominated the cost, so spawning it 15x was the test suite's biggest
    hotspot. Each lib gets its own ``executionEnvironments`` root so intra-lib imports
    resolve exactly as they would when checked in isolation.

    The shared suppression rules silence upstream limitations in the generated lib:
    - reportMissingTypeStubs: gemseo ships no stubs
    - reportMissingTypeArgument: NDArrayPydantic used bare to avoid pydantic
      runtime errors when GEMSEO passes numpy.float64 arrays
    - reportUnannotatedClassAttribute: self.input_grammar / self.output_grammar invoke
      property setters defined on BaseDiscipline, but GEMSEO ships no type stubs so
      basedpyright cannot see the parent property and treats the assignments as creating
      new unannotated attributes - a false positive caused by missing stubs

    The scaffolds get two more, scoped to their own execution environment, because
    their placeholder body is meant to be rewritten by the user:
    - reportUnreachable: ``return vars(outputs)`` follows ``raise NotImplementedError``
      until the user deletes the raise
    - reportImplicitOverride: ``_run`` has no ``@override``, a style choice left
      to the user's project
    """
    import json

    from gemseo_gantry.generator.lib_generator import generate_lib
    from gemseo_gantry.generator.scaffold_generator import generate_scaffold
    from gemseo_gantry.validation.pipeline import validate_toml

    project_dirs: list[Path] = []
    environments: list[dict[str, object]] = []
    for toml_path in sorted(FIXTURES_DIR.glob("*.toml")):
        problem = validate_toml(toml_path).problem
        project_dir = tmp_path / toml_path.stem
        generate_lib(problem, project_dir)
        scaffold_dir = project_dir / "disciplines"
        generate_scaffold(
            problem,
            disciplines_into=scaffold_dir,
            lib_dir=project_dir / "lib",
        )
        project_dirs.append(project_dir)
        # The most specific root comes first: basedpyright uses the first match, and
        # the project root holding the executor and post-processing script contains the other two.
        environments += [
            {"root": str(project_dir / "lib")},
            {
                "root": str(scaffold_dir),
                "extraPaths": [str(project_dir)],
                "reportUnreachable": "none",
                "reportImplicitOverride": "none",
            },
            {"root": str(project_dir)},
        ]

    config = {
        **PYRIGHT_SUPPRESS_RULES,
        "include": [str(d) for d in project_dirs],
        "executionEnvironments": environments,
    }
    (tmp_path / "pyrightconfig.json").write_text(
        json.dumps(config),
        encoding="utf-8",
    )

    result = subprocess.run(
        ["uv", "run", "basedpyright", "--project", str(tmp_path)],
        check=False,
        capture_output=True,
        text=True,
        cwd=str(PROJECT_ROOT),
    )
    assert result.returncode == 0, (
        "basedpyright found errors in generated libs or scaffolds:\n"
        f"{result.stdout}\n{result.stderr}"
    )


def test_generated_project_ruff_clean(tmp_path):
    """Generated lib/ and scaffolds pass ruff's default rules with no config.

    ``--isolated`` ignores this repo's ruff settings, so the check matches what a
    user sees in a fresh project. File names are snake_case (``aero_base.py``), so
    they pass ``N999`` without an exemption.
    """
    from gemseo_gantry.generator.lib_generator import generate_lib
    from gemseo_gantry.generator.scaffold_generator import generate_scaffold
    from gemseo_gantry.validation.pipeline import validate_toml

    project_dirs: list[Path] = []
    for toml_path in sorted(FIXTURES_DIR.glob("*.toml")):
        problem = validate_toml(toml_path).problem
        project_dir = tmp_path / toml_path.stem
        generate_lib(problem, project_dir)
        generate_scaffold(
            problem,
            disciplines_into=project_dir / "disciplines",
            lib_dir=project_dir / "lib",
        )
        project_dirs.append(project_dir)

    # Run from each project root so ruff sees lib/ and disciplines/ as first-party,
    # as it would in the user's project.
    for project_dir in project_dirs:
        result = subprocess.run(
            [sys.executable, "-m", "ruff", "check", "--isolated", "."],
            check=False,
            capture_output=True,
            text=True,
            cwd=str(project_dir),
        )
        assert result.returncode == 0, (
            f"ruff found problems in {project_dir.name}:\n"
            f"{result.stdout}\n{result.stderr}"
        )


# -- Grammar field defaults ------------------------------------------------------


def test_grammar_default_values(all_problem_defs, temp_generated_dir):
    """
    Test that generated grammar models have correct field defaults embedded via
    Field(default_factory=...), matching the default_value from the problem definition.
    """
    from gemseo_gantry.generator.lib_generator import generate_discipline_grammars

    generate_discipline_grammars(all_problem_defs, temp_generated_dir)

    # A categorical default is its label as is; the numeric ones broadcast.
    var_defaults = {
        var.name: var.default_value
        if isinstance(var.default_value, str)
        else np.array(var.default_values())
        for var in all_problem_defs.variables
        if var.default_value is not None
    }

    imported_modules = []
    try:
        for discipline in all_problem_defs.disciplines:
            module_name = f"generated.{discipline.module}_grammar"
            grammar_module = importlib.import_module(module_name)
            imported_modules.append(module_name)
            InputGrammar = getattr(grammar_module, f"{discipline.name}InputGrammar")

            for var_name in discipline.inputs:
                field_info = InputGrammar.model_fields.get(var_name)
                assert field_info is not None, (
                    f"Field '{var_name}' missing from {discipline.name}InputGrammar"
                )

                if var_name in var_defaults:
                    default = field_info.get_default(call_default_factory=True)
                    expected = var_defaults[var_name]
                    np.testing.assert_array_equal(
                        default,
                        expected,
                        err_msg=f"Default mismatch for '{var_name}' in {discipline.name}InputGrammar",
                    )
    finally:
        for module_name in imported_modules:
            sys.modules.pop(module_name, None)
        sys.modules.pop("generated", None)


@pytest.mark.parametrize(
    ("dimension", "default", "expected"),
    [(1, 2, [2]), (2, 2, [2, 2]), (2, [2.0], [2, 2]), (2, [2, 3], [2, 3])],
)
def test_discipline_runs_on_its_integer_defaults(
    temp_generated_dir, dimension, default, expected
):
    """GEMSEO accepts an integer input's default and an integer output's placeholder."""
    from gemseo_gantry.generator.lib_generator import (
        generate_discipline_bases,
        generate_discipline_grammars,
        generate_discipline_io,
        generate_variables,
    )
    from gemseo_gantry.generator.scaffold_generator import generate_disciplines
    from gemseo_gantry.model.data_model import (
        Discipline,
        ProblemDefinition,
        Variable,
    )

    problem = ProblemDefinition(
        variables=[
            Variable(
                name="n",
                data_type=DataType.INTEGER,
                dimension=dimension,
                default_value=default,
            ),
            Variable(name="m", data_type=DataType.INTEGER, dimension=dimension),
        ],
        disciplines=[
            Discipline(name="First", module="first", inputs=["n"], outputs=["m"])
        ],
    )
    generate_variables(problem, temp_generated_dir)
    generate_discipline_grammars(problem, temp_generated_dir)
    generate_discipline_io(problem, temp_generated_dir)
    generate_discipline_bases(problem, temp_generated_dir)
    disciplines_dir = temp_generated_dir / "disciplines"
    generate_disciplines(problem, disciplines_dir, temp_generated_dir)
    run_placeholder_stubs(disciplines_dir)

    module = importlib.import_module("generated.disciplines.first")
    discipline = module.First()
    discipline.execute()

    data = discipline.io.data
    assert data["n"].dtype == np.int64
    np.testing.assert_array_equal(data["n"], expected)
    assert data["m"].dtype == np.int64
    np.testing.assert_array_equal(data["m"], [0] * dimension)


# -- generate_lib + scaffold ----------------------------------------------------


def test_generate_lib_creates_lib_dir(all_problem_defs, tmp_path):
    """generate_lib() creates output_dir/lib/ with all expected lib files."""
    from gemseo_gantry.generator.lib_generator import generate_lib

    output_dir = tmp_path / "out"
    generate_lib(all_problem_defs, output_dir)

    lib_dir = output_dir / "lib"
    assert lib_dir.is_dir()
    assert (lib_dir / "variables.py").exists()
    assert (lib_dir / "design_space.py").exists()
    for discipline in all_problem_defs.disciplines:
        assert (lib_dir / f"{discipline.module}_grammar.py").exists()
        assert (lib_dir / f"{discipline.module}_io.py").exists()
        assert (lib_dir / f"{discipline.module}_base.py").exists()


def test_generate_lib_only_touches_lib(all_problem_defs, tmp_path):
    """generate_lib() never writes outside lib/ - scaffold/ is untouched."""
    from gemseo_gantry.generator.lib_generator import generate_lib

    output_dir = tmp_path / "out"
    scaffold_dir = output_dir / "scaffold"
    scaffold_dir.mkdir(parents=True)
    sentinel = scaffold_dir / "user_code.py"
    sentinel.write_text("# user code", encoding="utf-8")

    generate_lib(all_problem_defs, output_dir)

    assert sentinel.exists(), "generate_lib must not touch scaffold/"
    assert list(scaffold_dir.iterdir()) == [sentinel], (
        "generate_lib must not write scaffold files"
    )


def test_generate_lib_wipes_stale_lib(all_problem_defs, tmp_path):
    """Calling generate_lib twice removes stale lib files from the first call."""
    from gemseo_gantry.generator.lib_generator import generate_lib

    output_dir = tmp_path / "out"
    generate_lib(all_problem_defs, output_dir)
    stale = output_dir / "lib" / "stale_file.py"
    stale.write_text("# stale", encoding="utf-8")

    generate_lib(all_problem_defs, output_dir)

    assert not stale.exists(), "second generate_lib call should wipe stale_file.py"


# -- Problem layout (lib/) --------------------------------------------------------


def test_generate_lib_creates_only_lib(all_problem_defs, tmp_path):
    """
    generate_lib() creates lib/ with all expected lib files, and never creates scaffold/.
    The invariant: generate touches lib and nothing else.
    """
    from gemseo_gantry.generator.lib_generator import generate_lib

    output_dir = tmp_path / "generated"
    generate_lib(all_problem_defs, output_dir)

    lib_dir = output_dir / "lib"
    scaffold_dir = output_dir / "scaffold"

    assert lib_dir.is_dir(), "lib/ subdirectory was not created"
    assert not scaffold_dir.exists(), (
        "scaffold/ must not exist after generate_lib - it is not generated by this operation"
    )

    assert (lib_dir / "variables.py").exists()
    assert (lib_dir / "design_space.py").exists()
    for discipline in all_problem_defs.disciplines:
        assert (lib_dir / f"{discipline.module}_grammar.py").exists()
        assert (lib_dir / f"{discipline.module}_io.py").exists()
        assert (lib_dir / f"{discipline.module}_base.py").exists()

    for discipline in all_problem_defs.disciplines:
        assert not (lib_dir / f"{discipline.module}.py").exists(), (
            "Scaffold files must not appear in lib/"
        )


def test_discipline_scaffold_subclasses_base(all_problem_defs, temp_generated_dir):
    """Each generated scaffold class is a runtime subclass of its {Name}Base."""
    from gemseo_gantry.generator.lib_generator import (
        generate_discipline_bases,
        generate_discipline_grammars,
        generate_discipline_io,
        generate_variables,
    )
    from gemseo_gantry.generator.scaffold_generator import generate_disciplines

    generate_variables(all_problem_defs, temp_generated_dir)
    generate_discipline_grammars(all_problem_defs, temp_generated_dir)
    generate_discipline_io(all_problem_defs, temp_generated_dir)
    generate_discipline_bases(all_problem_defs, temp_generated_dir)
    generate_disciplines(all_problem_defs, temp_generated_dir, temp_generated_dir)

    for discipline in all_problem_defs.disciplines:
        base_mod = importlib.import_module(f"generated.{discipline.module}_base")
        scaffold_mod = importlib.import_module(f"generated.{discipline.module}")

        BaseClass = getattr(base_mod, f"{discipline.name}Base")
        ScaffoldClass = getattr(scaffold_mod, discipline.name)

        assert issubclass(ScaffoldClass, BaseClass), (
            f"{discipline.name} scaffold does not subclass {discipline.name}Base"
        )


# -- scaffold_generator tests --------------------------------------------------


@pytest.fixture
def scaffold_lib_setup(all_problem_defs, tmp_path):
    """Generate lib/ into a temp dir and return its path."""
    from gemseo_gantry.generator.lib_generator import generate_lib

    gen_dir = tmp_path / "generated"
    generate_lib(all_problem_defs, gen_dir)
    return gen_dir / "lib"


def test_scaffold_creates_target_dir(all_problem_defs, scaffold_lib_setup):
    """Non-existent target_dir is created; all disciplines are in result.written."""
    from gemseo_gantry.generator.scaffold_generator import generate_disciplines

    lib_dir = scaffold_lib_setup
    target_dir = lib_dir.parent.parent / "new_target"
    assert not target_dir.exists()

    result = generate_disciplines(all_problem_defs, target_dir, lib_dir)

    assert target_dir.exists()
    assert {a.path.name for a in result if a.status is ArtifactStatus.WRITTEN} == {
        f"{d.module}.py" for d in all_problem_defs.disciplines
    }
    assert all(a.status is ArtifactStatus.WRITTEN for a in result)
    for d in all_problem_defs.disciplines:
        assert (target_dir / f"{d.module}.py").exists()


def test_scaffold_write_once_skips_existing(
    all_problem_defs, scaffold_lib_setup, tmp_path
):
    """Second scaffold call skips all files; existing content is unchanged."""
    from gemseo_gantry.generator.scaffold_generator import generate_disciplines

    lib_dir = scaffold_lib_setup
    target_dir = tmp_path / "target"

    generate_disciplines(all_problem_defs, target_dir, lib_dir)

    # Capture file contents after first run
    first_contents = {
        d.name: (target_dir / f"{d.module}.py").read_bytes()
        for d in all_problem_defs.disciplines
    }

    result2 = generate_disciplines(all_problem_defs, target_dir, lib_dir)

    assert {a.path.name for a in result2 if a.status is ArtifactStatus.SKIPPED} == {
        f"{d.module}.py" for d in all_problem_defs.disciplines
    }
    assert all(a.status is ArtifactStatus.SKIPPED for a in result2)
    for d in all_problem_defs.disciplines:
        assert (target_dir / f"{d.module}.py").read_bytes() == first_contents[d.name]


def test_scaffold_never_overwrites_edited_file(
    all_problem_defs, scaffold_lib_setup, tmp_path
):
    """An edited discipline file is kept and reported as SKIPPED."""
    from gemseo_gantry.generator.scaffold_generator import generate_disciplines

    lib_dir = scaffold_lib_setup
    target_dir = tmp_path / "target"

    generate_disciplines(all_problem_defs, target_dir, lib_dir)

    first_discipline = all_problem_defs.disciplines[0]
    edited_file = target_dir / f"{first_discipline.module}.py"
    edited_file.write_text("# edited", encoding="utf-8")

    result = generate_disciplines(all_problem_defs, target_dir, lib_dir)

    assert all(a.status is ArtifactStatus.SKIPPED for a in result)
    assert edited_file.read_text(encoding="utf-8") == "# edited"


# -- Scaffold stub behaviour ---------------------------------------------------


def test_discipline_scaffold_raises_not_implemented(
    all_problem_defs, temp_generated_dir
):
    """Default scaffold _run raises NotImplementedError."""
    import importlib.util

    import numpy as np

    from gemseo_gantry.generator.lib_generator import generate_lib
    from gemseo_gantry.generator.scaffold_generator import generate_disciplines

    lib_dir = temp_generated_dir / "lib"
    generate_lib(all_problem_defs, temp_generated_dir)
    target_dir = temp_generated_dir.parent / "scaffold_default"
    generate_disciplines(all_problem_defs, target_dir, lib_dir)

    for discipline in all_problem_defs.disciplines:
        scaffold_file = target_dir / f"{discipline.module}.py"
        spec = importlib.util.spec_from_file_location(discipline.name, scaffold_file)
        assert spec is not None
        assert spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        cls = getattr(mod, discipline.name)
        instance = cls()
        input_data = {var_name: np.array([0.0]) for var_name in discipline.inputs}
        with pytest.raises(NotImplementedError):
            instance._run(input_data)


# -- End-to-end scenario execution ---------------------------------------------


# Fixtures the end-to-end run leaves out. Each one exists for another test.
_NOT_RUN_END_TO_END = {
    # No scenario to run.
    "disciplines_spec_without_scenario",
    "gemseo_format_simple",
    # The placeholder stubs' zero outputs make it infeasible, so MNBI raises.
    # test_solved_e2e runs it with real physics.
    "binh_korn",
}


@pytest.mark.parametrize(
    "toml_path",
    [
        path
        for path in sorted(FIXTURES_DIR.glob("*.toml"))
        if path.stem not in _NOT_RUN_END_TO_END
    ],
    ids=lambda path: path.stem,
)
def test_generated_executor_runs_scenario_end_to_end(toml_path, tmp_path):
    """Generated execute_<ScenarioName>() constructs and fully executes the scenario."""
    from gemseo_gantry.validation.pipeline import validate_toml

    problem = validate_toml(toml_path).problem

    from gemseo_gantry.generator.lib_generator import generate_lib
    from gemseo_gantry.generator.scaffold_generator import (
        generate_disciplines,
        generate_scenario_executor,
    )

    # Build package structure under tmp_path/study/ so absolute imports resolve.
    # import_root = study/  (added to sys.path), since generated/ is a package
    # study/generated/lib/   <- lib
    # study/disciplines/     <- stubs, run on their placeholder outputs
    # study/scenarios/       <- executor
    import_root = tmp_path / "study"
    import_root.mkdir()

    gen_dir = import_root / "generated"
    generate_lib(problem, gen_dir)
    (gen_dir / "__init__.py").touch()
    lib_dir = gen_dir / "lib"

    disciplines_dir = import_root / "disciplines"
    disciplines_dir.mkdir()
    (disciplines_dir / "__init__.py").write_text("", encoding="utf-8")
    generate_disciplines(problem, disciplines_dir, lib_dir)
    run_placeholder_stubs(disciplines_dir)

    scenarios_dir = import_root / "scenarios"
    generate_scenario_executor(problem, scenarios_dir, lib_dir, disciplines_dir)
    # scenarios/ has no __init__.py, so it imports as a namespace package

    from gemseo.scenario import EvaluationScenario, MDOScenario

    sys.path.insert(0, str(import_root))
    imported = []
    try:
        # Only root scenarios get an executor; it constructs their sub-scenarios.
        for scenario in problem.root_scenarios:
            mod_name = f"scenarios.execute_{scenario.module}"
            mod = importlib.import_module(mod_name)
            imported.append(mod_name)
            execute_fn = getattr(mod, f"execute_{scenario.module}")
            result_scenario = execute_fn()
            expected = EvaluationScenario if scenario.is_sampling_only else MDOScenario
            assert type(result_scenario) is expected
    finally:
        for mod_name in imported:
            sys.modules.pop(mod_name, None)
        for key in list(sys.modules.keys()):
            if key.startswith(("scenarios.", "disciplines.", "generated.")):
                sys.modules.pop(key, None)
        for bare in ("scenarios", "disciplines", "generated"):
            sys.modules.pop(bare, None)
        sys.path.remove(str(import_root))


def test_generated_executor_runs_the_doe_alternative(tmp_path):
    """The executor's commented-out LHS alternative runs once uncommented."""
    from gemseo_gantry.generator.lib_generator import generate_lib
    from gemseo_gantry.generator.scaffold_generator import (
        generate_disciplines,
        generate_scenario_executor,
    )
    from gemseo_gantry.validation.pipeline import validate_toml

    problem = validate_toml(FIXTURES_DIR / "sellar.toml").problem
    (root,) = problem.root_scenarios
    import_root = tmp_path / "study"
    gen_dir = import_root / "generated"
    generate_lib(problem, gen_dir)
    (gen_dir / "__init__.py").touch()
    disciplines_dir = import_root / "disciplines"
    disciplines_dir.mkdir()
    (disciplines_dir / "__init__.py").touch()
    generate_disciplines(problem, disciplines_dir, gen_dir / "lib")
    run_placeholder_stubs(disciplines_dir)
    generate_scenario_executor(
        problem, import_root / "scenarios", gen_dir / "lib", disciplines_dir
    )
    executor = import_root / "scenarios" / f"execute_{root.module}.py"
    text = executor.read_text(encoding="utf-8")
    lhs_lines = [line for line in text.splitlines() if "LHS_Settings" in line]
    assert len(lhs_lines) == 2
    for line in lhs_lines:
        text = text.replace(line, line.replace("# ", "", 1))
    executor.write_text(text, encoding="utf-8")

    result = subprocess.run(
        [sys.executable, "-m", f"scenarios.execute_{root.module}"],
        cwd=import_root,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert (import_root / "scenarios" / f"{root.module}.h5").exists()
