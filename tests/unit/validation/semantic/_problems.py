"""Builders for the problem definitions the semantic tests check."""

from gemseo_gantry.parser.toml_data_model import (
    TomlDiscipline,
    TomlObjective,
    TomlProblemDefinition,
    TomlScenario,
    TomlVariable,
)


def make_problem(disciplines=None, variables=None, scenarios=None):
    # model_construct bypasses validators - lets us build invalid states for testing
    return TomlProblemDefinition.model_construct(
        disciplines=disciplines or {},
        variables=variables or [],
        scenarios=scenarios or {},
    )


def make_discipline(inputs=(), outputs=()):
    return TomlDiscipline(inputs=list(inputs), outputs=list(outputs))


def make_variable(
    name, unit="m", data_type="real", dimension=1, lower_bound=None, upper_bound=None
):
    return TomlVariable(
        name=name,
        unit=unit,
        data_type=data_type,
        dimension=dimension,
        lower_bound=lower_bound,
        upper_bound=upper_bound,
    )


def make_variable_with_default(name, default, lower=None, upper=None):
    return TomlVariable(
        name=name,
        unit="m",
        data_type="real",
        dimension=1,
        default_value=default,
        lower_bound=lower,
        upper_bound=upper,
    )


def make_scenario(disciplines, objective_var="y"):
    return TomlScenario(
        design_variables=[],
        disciplines=list(disciplines),
        objectives=[TomlObjective(variable=objective_var)],
    )


def make_nested_problem(sub_objectives, *, y_dimension=1):
    """A root scenario ``root`` nesting a sub-scenario ``sub``."""
    return make_problem(
        disciplines={
            "d": make_discipline(inputs=["x", "z"], outputs=["y", "w"]),
            "e": make_discipline(inputs=["y"], outputs=["obj"]),
        },
        variables=[
            make_variable("x"),
            make_variable("z"),
            make_variable("y", dimension=y_dimension),
            make_variable("w"),
            make_variable("obj"),
        ],
        scenarios={
            "sub": TomlScenario(
                design_variables=["z"],
                disciplines=["d"],
                objectives=[TomlObjective(variable=v) for v in sub_objectives],
            ),
            "root": TomlScenario(
                design_variables=["x"],
                disciplines=["sub", "e"],
                objectives=[TomlObjective(variable="obj"), TomlObjective(variable="w")],
            ),
        },
    )


def parse_problem(toml_dict):
    return TomlProblemDefinition.model_validate(toml_dict)


def base_problem_dict():
    return {
        "disciplines": {"disc_a": {"inputs": ["x"], "outputs": ["obj"]}},
        "variables": [
            {
                "name": "x",
                "data_type": "real",
                "dimension": 1,
                "lower_bound": 0.0,
                "upper_bound": 1.0,
                "default_value": 0.5,
            },
            {"name": "obj", "data_type": "real", "dimension": 1},
        ],
        "scenarios": {
            "main": {
                "design_variables": ["x"],
                "disciplines": ["disc_a"],
                "objectives": [{"variable": "obj"}],
            }
        },
    }
