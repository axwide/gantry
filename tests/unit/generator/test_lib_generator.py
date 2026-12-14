from pathlib import Path

import pytest

from gemseo_gantry.artifacts import ArtifactKind, ArtifactStatus, GeneratedArtifact
from gemseo_gantry.generator.lib_generator import (
    generate_design_space,
    generate_discipline_bases,
    generate_discipline_grammars,
    generate_discipline_io,
    generate_scenario,
    generate_variables,
)

_TOML_PATH = Path(__file__).parent.parent.parent / "fixtures" / "sellar.toml"


def _discipline_modules():
    """Discipline modules from the TOML fixture, resolved at collection time so
    each discipline can be a separate parametrized test case."""
    from gemseo_gantry.parser.toml_parser import parse_toml

    return [d.module for d in parse_toml(_TOML_PATH).disciplines]


DISCIPLINE_MODULES = _discipline_modules()


@pytest.fixture(scope="module")
def grammars_dir(problem_def, tmp_path_factory):
    """Generate all discipline grammars once for the module."""
    from gemseo_gantry.generator.lib_generator import generate_discipline_grammars

    out = tmp_path_factory.mktemp("grammars")
    generate_discipline_grammars(problem_def, out)
    return out


@pytest.fixture(scope="module")
def io_dir(problem_def, tmp_path_factory):
    """Generate variables + all discipline IO once for the module."""
    from gemseo_gantry.generator.lib_generator import (
        generate_discipline_io,
        generate_variables,
    )

    out = tmp_path_factory.mktemp("io")
    generate_variables(problem_def, out)
    generate_discipline_io(problem_def, out)
    return out


@pytest.fixture(scope="module")
def bases_dir(problem_def, tmp_path_factory):
    """Generate all prerequisites + discipline bases once for the module."""
    from gemseo_gantry.generator.lib_generator import (
        generate_discipline_bases,
        generate_discipline_grammars,
        generate_discipline_io,
        generate_variables,
    )

    out = tmp_path_factory.mktemp("bases")
    generate_variables(problem_def, out)
    generate_discipline_io(problem_def, out)
    generate_discipline_grammars(problem_def, out)
    generate_discipline_bases(problem_def, out)
    return out


def test_generate_discipline_grammars_complete(problem_def, grammars_dir):
    generated = {
        f.stem.removesuffix("_grammar") for f in grammars_dir.glob("*_grammar.py")
    }
    assert generated == {d.module for d in problem_def.disciplines}


@pytest.mark.parametrize("module", DISCIPLINE_MODULES)
def test_generate_discipline_grammars(grammars_dir, snapshot, module):
    content = (grammars_dir / f"{module}_grammar.py").read_text(encoding="utf-8")
    assert content == snapshot


def test_generate_discipline_io_complete(problem_def, io_dir):
    generated = {f.stem.removesuffix("_io") for f in io_dir.glob("*_io.py")}
    assert generated == {d.module for d in problem_def.disciplines}


@pytest.mark.parametrize("module", DISCIPLINE_MODULES)
def test_generate_discipline_io(io_dir, snapshot, module):
    content = (io_dir / f"{module}_io.py").read_text(encoding="utf-8")
    assert content == snapshot


def test_generate_discipline_bases_complete(problem_def, bases_dir):
    generated = {f.stem.removesuffix("_base") for f in bases_dir.glob("*_base.py")}
    assert generated == {d.module for d in problem_def.disciplines}


@pytest.mark.parametrize("module", DISCIPLINE_MODULES)
def test_generate_discipline_bases(bases_dir, snapshot, module):
    content = (bases_dir / f"{module}_base.py").read_text(encoding="utf-8")
    assert content == snapshot


def test_generate_variables(problem_def, temp_generated_dir, snapshot):
    from gemseo_gantry.generator.lib_generator import generate_variables

    generate_variables(problem_def, temp_generated_dir)
    content = (temp_generated_dir / "variables.py").read_text(encoding="utf-8")
    assert content == snapshot


def test_generate_design_space(problem_def, temp_generated_dir, snapshot):
    from gemseo_gantry.generator.lib_generator import generate_design_space

    generate_design_space(problem_def, temp_generated_dir)
    content = (temp_generated_dir / "design_space.py").read_text(encoding="utf-8")
    assert content == snapshot


def test_generate_scenario(problem_def, temp_generated_dir, snapshot):
    from gemseo_gantry.generator.lib_generator import generate_scenario

    generate_scenario(problem_def, temp_generated_dir)
    scenario = problem_def.scenarios[0]
    content = (temp_generated_dir / f"{scenario.module}.py").read_text(encoding="utf-8")
    assert content == snapshot


def test_generate_scenario_keeps_constraint_sign_and_value(tmp_path):
    """A ``>`` constraint with a nonzero bound reaches add_constraint intact."""
    from gemseo_gantry.generator.lib_generator import generate_scenario
    from gemseo_gantry.parser.toml_parser import parse_toml

    fixture = (
        Path(__file__).parent.parent.parent / "fixtures" / "array_dimensioned.toml"
    )
    toml = tmp_path / "problem.toml"
    toml.write_text(
        fixture.read_text(encoding="utf-8").replace(
            'operator = "<"\nvalue = 0.0', 'operator = ">"\nvalue = 1.5'
        ),
        encoding="utf-8",
    )
    problem = parse_toml(toml)

    generate_scenario(problem, tmp_path)
    content = (tmp_path / f"{problem.scenarios[0].module}.py").read_text(
        encoding="utf-8"
    )

    assert "positive=True" in content
    assert "value=1.5" in content


def test_generate_lib_returns_artifacts(problem_def, tmp_path):
    from gemseo_gantry.artifacts import ArtifactKind, ArtifactStatus
    from gemseo_gantry.generator.lib_generator import generate_lib

    artifacts = generate_lib(problem_def, tmp_path)

    lib_dir = tmp_path / "lib"
    # every artifact is a real file under lib/, all WRITTEN
    assert artifacts, "expected a non-empty artifact list"
    assert all(a.status is ArtifactStatus.WRITTEN for a in artifacts)
    assert all(a.path.parent == lib_dir for a in artifacts)
    by_path = {a.path: a.kind for a in artifacts}
    assert by_path[lib_dir / "__init__.py"] is ArtifactKind.PACKAGE_INIT
    assert by_path[lib_dir / "variables.py"] is ArtifactKind.VARIABLES
    assert by_path[lib_dir / "design_space.py"] is ArtifactKind.DESIGN_SPACE


def test_build_lib_with_problem_def_returns_lib_path(problem_def, tmp_path):
    from gemseo_gantry.generator.lib_generator import generate_lib

    generate_lib(problem_def, tmp_path)

    assert (tmp_path / "lib").is_dir()
    assert (tmp_path / "lib" / "__init__.py").exists()


def test_build_lib_custom_package_name(problem_def, tmp_path):
    from gemseo_gantry.generator.lib_generator import generate_lib

    generate_lib(problem_def, tmp_path, lib_name="mylib")

    assert (tmp_path / "mylib").is_dir()


def test_build_lib_leaves_the_output_dir_alone(problem_def, tmp_path):
    from gemseo_gantry.generator.lib_generator import generate_lib

    generate_lib(problem_def, tmp_path)

    assert [p.name for p in tmp_path.iterdir()] == ["lib"]


# -- integer variable type propagation ------------------------------------------


def _mixed_type_problem_def():
    from gemseo_gantry.parser.toml_parser import parse_toml

    return parse_toml(
        Path(__file__).parent.parent.parent / "fixtures" / "mixed_types.toml"
    )


def test_generate_discipline_grammars_integer_field(tmp_path):
    """An integer variable's grammar field is constrained to int64 via NDArrayPydantic."""
    from gemseo_gantry.generator.lib_generator import generate_discipline_grammars

    problem = _mixed_type_problem_def()
    generate_discipline_grammars(problem, tmp_path)

    content = (tmp_path / "discipline_1_grammar.py").read_text(encoding="utf-8")
    assert "n: NDArrayPydantic[np.int64]" in content
    assert "x: NDArrayPydantic" in content
    assert "x: NDArrayPydantic[np.int64]" not in content


def test_generate_discipline_io_integer_field(tmp_path):
    """An integer variable's IO field is annotated NDArray[np.integer]."""
    from gemseo_gantry.generator.lib_generator import (
        generate_discipline_io,
        generate_variables,
    )

    problem = _mixed_type_problem_def()
    generate_variables(problem, tmp_path)
    generate_discipline_io(problem, tmp_path)

    content = (tmp_path / "discipline_1_io.py").read_text(encoding="utf-8")
    assert "n: NDArray[np.integer]" in content
    assert "x: NDArray[np.floating]" in content


# -- _display_description unit tests --------------------------------------------


def test_display_description_both_present():
    from gemseo_gantry.generator.lib_generator import _display_description

    assert _display_description("Orbit altitude", "km") == "Orbit altitude [km]"


def test_display_description_unit_none():
    from gemseo_gantry.generator.lib_generator import _display_description

    assert _display_description("Orbit altitude", None) == "Orbit altitude"


def test_display_description_unit_empty_string():
    from gemseo_gantry.generator.lib_generator import _display_description

    assert _display_description("Orbit altitude", "") == "Orbit altitude"


def test_display_description_desc_none_unit_present():
    from gemseo_gantry.generator.lib_generator import _display_description

    assert _display_description(None, "km") == "[km]"


def test_display_description_both_none():
    from gemseo_gantry.generator.lib_generator import _display_description

    assert _display_description(None, None) == ""


def test_display_description_both_empty():
    from gemseo_gantry.generator.lib_generator import _display_description

    assert _display_description("", "") == ""


def test_display_description_whitespace_description():
    from gemseo_gantry.generator.lib_generator import _display_description

    assert _display_description("  ", "km") == "[km]"


def test_display_description_whitespace_unit():
    from gemseo_gantry.generator.lib_generator import _display_description

    assert _display_description("Orbit altitude", "  ") == "Orbit altitude"


def test_generate_variables_includes_unit_in_docstring(tmp_path):
    from gemseo_gantry.generator.lib_generator import generate_variables
    from gemseo_gantry.model.data_model import Discipline, ProblemDefinition, Variable

    problem = ProblemDefinition(
        variables=[
            Variable(
                name="altitude",
                unit="km",
                data_type="real",
                dimension=1,
                description="Orbit altitude",
            ),
        ],
        disciplines=[Discipline(name="d", module="d", inputs=["altitude"])],
    )
    generate_variables(problem, tmp_path)
    content = (tmp_path / "variables.py").read_text()
    assert "Orbit altitude [km]" in content


def test_generate_variables_no_brackets_when_unit_absent(tmp_path):
    from gemseo_gantry.generator.lib_generator import generate_variables
    from gemseo_gantry.model.data_model import Discipline, ProblemDefinition, Variable

    problem = ProblemDefinition(
        variables=[
            Variable(
                name="altitude",
                unit=None,
                data_type="real",
                dimension=1,
                description="Orbit altitude",
            ),
        ],
        disciplines=[Discipline(name="d", module="d", inputs=["altitude"])],
    )
    generate_variables(problem, tmp_path)
    content = (tmp_path / "variables.py").read_text()
    assert "Orbit altitude" in content
    assert "[]" not in content


def test_generate_grammar_includes_unit_in_field_description(tmp_path):
    from gemseo_gantry.generator.lib_generator import generate_discipline_grammars
    from gemseo_gantry.model.data_model import Discipline, ProblemDefinition, Variable

    problem = ProblemDefinition(
        variables=[
            Variable(
                name="x",
                unit="m",
                data_type="real",
                dimension=1,
                description="Position",
            ),
            Variable(
                name="y", unit="N", data_type="real", dimension=1, description="Force"
            ),
        ],
        disciplines=[
            Discipline(name="disc", module="disc", inputs=["x"], outputs=["y"])
        ],
    )
    generate_discipline_grammars(problem, tmp_path)
    content = (tmp_path / "disc_grammar.py").read_text()
    assert "Position [m]" in content
    assert "Force [N]" in content


def test_generate_grammar_unit_only_no_description(tmp_path):
    from gemseo_gantry.generator.lib_generator import generate_discipline_grammars
    from gemseo_gantry.model.data_model import Discipline, ProblemDefinition, Variable

    problem = ProblemDefinition(
        variables=[
            Variable(name="x", unit="m", data_type="real", dimension=1),
        ],
        disciplines=[Discipline(name="disc", module="disc", inputs=["x"], outputs=[])],
    )
    generate_discipline_grammars(problem, tmp_path)
    content = (tmp_path / "disc_grammar.py").read_text()
    assert "[m]" in content


def test_generate_grammar_no_brackets_when_both_absent(tmp_path):
    from gemseo_gantry.generator.lib_generator import generate_discipline_grammars
    from gemseo_gantry.model.data_model import Discipline, ProblemDefinition, Variable

    problem = ProblemDefinition(
        variables=[
            Variable(name="x", unit=None, data_type="real", dimension=1),
        ],
        disciplines=[Discipline(name="disc", module="disc", inputs=["x"], outputs=[])],
    )
    generate_discipline_grammars(problem, tmp_path)
    content = (tmp_path / "disc_grammar.py").read_text()
    assert "[]" not in content
    assert "Field" not in content


def test_generate_grammar_vector_default_emits_full_array(tmp_path):
    from gemseo_gantry.generator.lib_generator import generate_discipline_grammars
    from gemseo_gantry.model.data_model import Discipline, ProblemDefinition, Variable

    problem = ProblemDefinition(
        variables=[
            Variable(
                name="x",
                data_type="real",
                dimension=3,
                default_value=[1.0, 2.0, 3.0],
            ),
        ],
        disciplines=[Discipline(name="disc", module="disc", inputs=["x"])],
    )
    generate_discipline_grammars(problem, tmp_path)
    content = (tmp_path / "disc_grammar.py").read_text()
    assert "np.array([1.0, 2.0, 3.0])" in content


def test_generate_grammar_scalar_default_unchanged(tmp_path):
    """Dimension-1 scalar default still renders as a single-element array."""
    from gemseo_gantry.generator.lib_generator import generate_discipline_grammars
    from gemseo_gantry.model.data_model import Discipline, ProblemDefinition, Variable

    problem = ProblemDefinition(
        variables=[
            Variable(name="x", data_type="real", dimension=1, default_value=5.0),
        ],
        disciplines=[Discipline(name="disc", module="disc", inputs=["x"])],
    )
    generate_discipline_grammars(problem, tmp_path)
    content = (tmp_path / "disc_grammar.py").read_text()
    assert "np.array([5.0])" in content


def test_helpers_return_written_artifacts(problem_def, tmp_path):
    assert generate_variables(problem_def, tmp_path) == [
        GeneratedArtifact(tmp_path / "variables.py", ArtifactKind.VARIABLES)
    ]
    assert generate_design_space(problem_def, tmp_path) == [
        GeneratedArtifact(tmp_path / "design_space.py", ArtifactKind.DESIGN_SPACE)
    ]

    grammars = generate_discipline_grammars(problem_def, tmp_path)
    assert grammars == [
        GeneratedArtifact(
            tmp_path / f"{d.module}_grammar.py", ArtifactKind.DISCIPLINE_GRAMMAR
        )
        for d in problem_def.disciplines
    ]

    ios = generate_discipline_io(problem_def, tmp_path)
    assert ios == [
        GeneratedArtifact(tmp_path / f"{d.module}_io.py", ArtifactKind.DISCIPLINE_IO)
        for d in problem_def.disciplines
    ]

    bases = generate_discipline_bases(problem_def, tmp_path)
    assert bases == [
        GeneratedArtifact(
            tmp_path / f"{d.module}_base.py", ArtifactKind.DISCIPLINE_BASE
        )
        for d in problem_def.disciplines
    ]

    scenarios = generate_scenario(problem_def, tmp_path)
    assert scenarios == [
        GeneratedArtifact(tmp_path / f"{s.module}.py", ArtifactKind.SCENARIO)
        for s in problem_def.scenarios
    ]

    # all lib helpers report WRITTEN status
    for artifact in [*grammars, *ios, *bases, *scenarios]:
        assert artifact.status is ArtifactStatus.WRITTEN
