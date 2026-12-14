"""What gantry generates for categorical variables."""

from pathlib import Path

import pytest

_TOML_PATH = Path(__file__).parents[2] / "fixtures" / "categorical.toml"

# The files that change with a categorical variable: one discipline takes a
# categorical design variable and outputs a categorical coupling.
_FILES = [
    "out/lib/design_space.py",
    "out/lib/material_selector_grammar.py",
    "out/lib/material_selector_io.py",
    "disciplines/material_selector.py",
    "execute_plate.py",
    "postprocess_plate.py",
]


@pytest.fixture(scope="module")
def generated(tmp_path_factory):
    from gemseo_gantry.generator.lib_generator import generate_lib
    from gemseo_gantry.generator.scaffold_generator import generate_scaffold
    from gemseo_gantry.parser.toml_parser import parse_toml

    root = tmp_path_factory.mktemp("categorical")
    problem = parse_toml(_TOML_PATH)
    generate_lib(problem, root / "out")
    (root / "out" / "__init__.py").touch()
    generate_scaffold(
        problem,
        disciplines_into=root / "disciplines",
        lib_dir=root / "out" / "lib",
        scripts_dir=root,
    )
    return root


@pytest.mark.parametrize("path", _FILES)
def test_categorical_output(generated, snapshot, path):
    assert (generated / path).read_text(encoding="utf-8") == snapshot


@pytest.mark.parametrize(
    ("sub_type", "root_type", "objective_dimension", "expected"),
    [
        (None, "real", 1, ("SLSQP_Settings", "SLSQP_Settings")),
        (None, "categorical", 1, ("SLSQP_Settings", "LHS_Settings")),
        ("real", "real", 1, ("SLSQP_Settings", "COBYQA_Settings")),
        ("categorical", "real", 1, ("LHS_Settings", "COBYQA_Settings")),
        ("categorical", "categorical", 1, ("LHS_Settings", "LHS_Settings")),
        (None, "real", 2, ("SLSQP_Settings", "MNBI_Settings(SLSQP_Settings)")),
        ("real", "real", 2, ("SLSQP_Settings", "MNBI_Settings(COBYQA_Settings)")),
    ],
)
def test_placeholder_algorithm(sub_type, root_type, objective_dimension, expected):
    """A categorical design variable gets a DOE, a bilevel root COBYQA, else SLSQP.

    A root with a vector objective runs that optimizer inside MNBI.
    """
    from gemseo_gantry.generator.scaffold_generator import _placeholder_algorithm
    from gemseo_gantry.model.data_model import (
        Discipline,
        Objective,
        ProblemDefinition,
        Scenario,
        Variable,
    )

    def var(name, data_type, dimension=1):
        categories = ["a", "b"] if data_type == "categorical" else None
        return Variable(
            name=name, data_type=data_type, dimension=dimension, categories=categories
        )

    def described(algorithm):
        if algorithm.sub_optim is None:
            return algorithm.settings_cls
        return f"{algorithm.settings_cls}({algorithm.sub_optim.settings_cls})"

    root_disciplines = ["D"]
    scenarios = []
    if sub_type is not None:
        scenarios.append(
            Scenario(
                name="Sub",
                module="sub",
                design_variables=["s"],
                disciplines=["D"],
                objectives=[Objective(variable="y")],
                constraints=[],
            )
        )
        root_disciplines = ["Sub"]
    root = Scenario(
        name="Root",
        module="root",
        design_variables=["r"],
        disciplines=root_disciplines,
        objectives=[Objective(variable="y")],
        constraints=[],
    )
    problem = ProblemDefinition(
        variables=[
            var("s", sub_type or "real"),
            var("r", root_type),
            var("y", "real", objective_dimension),
        ],
        disciplines=[
            Discipline(name="D", module="d", inputs=["s", "r"], outputs=["y"])
        ],
        scenarios=[*scenarios, root],
    )
    got = (
        described(_placeholder_algorithm(problem, scenarios[0], is_root=False))
        if scenarios
        else "SLSQP_Settings",
        described(_placeholder_algorithm(problem, root, is_root=True)),
    )
    assert got == expected


def test_description_with_quotes_and_backslashes_stays_a_string(tmp_path):
    """A description is written as a Python string literal, however it's spelled."""
    import ast

    from gemseo_gantry.generator.lib_generator import generate_discipline_grammars
    from gemseo_gantry.parser.toml_parser import parse_toml

    problem = parse_toml(_TOML_PATH)
    description = 'Choose "steel" or \\ "wood"\nnext'
    problem.variables[0].description = description
    generate_discipline_grammars(problem, tmp_path)

    tree = ast.parse((tmp_path / "material_selector_grammar.py").read_text())
    descriptions = [
        node.value.value
        for node in ast.walk(tree)
        if isinstance(node, ast.keyword)
        and node.arg == "description"
        and isinstance(node.value, ast.Constant)
    ]
    assert description in descriptions


def test_postprocess_plots_numeric_columns_only(tmp_path):
    """A DOE's scatter plot matrix gets the numeric design variables and objectives."""
    from gemseo_gantry.generator.scaffold_generator import generate_postprocess_script
    from gemseo_gantry.parser.toml_parser import parse_toml

    problem = parse_toml(_TOML_PATH)
    generate_postprocess_script(problem, tmp_path)
    text = (tmp_path / "postprocess_plate.py").read_text()
    assert 'variable_names=["thickness", "cost"]' in text
