"""Turn a problem-definition TOML into the internal problem model."""

from __future__ import annotations

import tomllib
from os import PathLike
from pathlib import Path

from ..model.data_model import (
    Constraint,
    Discipline,
    Objective,
    ProblemDefinition,
    Scenario,
    Variable,
)
from .toml_data_model import TomlProblemDefinition
from .utils import class_name, module_name, variable_name


def build_problem_definition(validated: TomlProblemDefinition) -> ProblemDefinition:
    """Transform a validated TomlProblemDefinition into the internal ProblemDefinition."""
    disciplines = [
        Discipline(
            name=class_name(key),
            module=module_name(key),
            inputs=[variable_name(var) for var in toml_disc.inputs],
            outputs=[variable_name(var) for var in toml_disc.outputs],
        )
        for key, toml_disc in validated.disciplines.items()
    ]

    variables: list[Variable] = [
        Variable(
            name=variable_name(var.name),
            unit=var.unit,
            data_type=var.data_type,
            dimension=var.dimension,
            description=var.description,
            lower_bound=var.lower_bound,
            upper_bound=var.upper_bound,
            default_value=var.default_value,
            categories=var.categories,
            choices=var.choices,
        )
        for var in validated.variables
    ]

    scenarios: list[Scenario] = [
        Scenario(
            name=class_name(key),
            module=module_name(key),
            design_variables=[variable_name(var) for var in ts.design_variables],
            disciplines=[class_name(disc) for disc in ts.disciplines],
            formulation=ts.formulation,
            objectives=[
                Objective(
                    variable=variable_name(obj.variable),
                    maximize=obj.maximize,
                )
                for obj in ts.objectives
            ],
            constraints=[
                Constraint(
                    variable=variable_name(con.variable),
                    operator=con.operator,
                    value=con.value,
                )
                for con in ts.constraints
            ],
            observables=[variable_name(obs) for obs in ts.observables],
        )
        for key, ts in validated.scenarios.items()
    ]

    problem = ProblemDefinition(
        variables=variables, disciplines=disciplines, scenarios=scenarios
    )

    design_var_names = {dv for s in scenarios for dv in s.design_variables}
    for var in problem.variables:
        if var.name in design_var_names:
            var.is_design_variable = True

    return problem


def parse_toml(file: str | PathLike[str]) -> ProblemDefinition:
    """Parse a TOML problem definition file into a ProblemDefinition."""
    with Path(file).open("rb") as f:
        raw = tomllib.load(f)
    validated = TomlProblemDefinition.model_validate(raw)
    return build_problem_definition(validated)
