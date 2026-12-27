"""Checks on variable bounds, defaults and types."""

from __future__ import annotations

from ...diagnostics import Diagnostic, DiagnosticCode, toml_path
from ...model.data_model import SAMPLED_DATA_TYPES, DataType
from ...parser.toml_data_model import TomlProblemDefinition
from ._common import (
    categorical_variable_names,
    indexed_design_variables,
    is_unbounded,
    per_component,
)


def check_equal_bounds(parsed: TomlProblemDefinition) -> list[Diagnostic]:
    """Warn about variables pinned by equal bounds or a single choice.

    GEMSEO accepts both, but such a component is a constant, so the settings
    are likely a mistake whether or not the variable is a design variable today.
    """
    warnings = []
    for index, var in enumerate(parsed.variables):
        if var.choices and len(set(var.choices)) == 1:
            warnings.append(
                Diagnostic(
                    DiagnosticCode.EQUAL_BOUNDS,
                    f"Variable {var.name!r}: choices has a single value, which "
                    f"pins it to a constant.",
                    loc=toml_path("variables", index),
                )
            )
        if var.lower_bound is None or var.upper_bound is None:
            continue
        lowers = per_component(var.lower_bound, var.dimension)
        uppers = per_component(var.upper_bound, var.dimension)
        if any(lower == upper for lower, upper in zip(lowers, uppers, strict=False)):
            warnings.append(
                Diagnostic(
                    DiagnosticCode.EQUAL_BOUNDS,
                    f"Variable {var.name!r}: lower_bound equals upper_bound for at "
                    f"least one component, which pins it to a constant.",
                    loc=toml_path("variables", index),
                )
            )
    return warnings


def check_design_variable_has_default(
    parsed: TomlProblemDefinition,
) -> list[Diagnostic]:
    # A design variable needs a starting point (x0). GEMSEO has no current value
    # for it without a default, so a scenario cannot begin optimizing. Coupling
    # and other non-design variables may omit their default, and so may the
    # design variables of scenarios that are only sampled.
    """Check that every numeric design variable to optimize has a default value."""
    optimized = {
        name
        for scenario in parsed.scenarios.values()
        if scenario.objectives
        for name in scenario.design_variables
    }
    return [
        Diagnostic(
            DiagnosticCode.DESIGN_VARIABLE_WITHOUT_DEFAULT,
            f"Design variable {var.name!r}: default_value is required - it is the "
            f"optimization starting point (x0); GEMSEO has no current value for "
            f"the variable without it.",
            loc=toml_path("variables", index),
        )
        for index, var in indexed_design_variables(parsed)
        # A categorical design variable is sampled by a DOE, which needs none.
        if var.name in optimized
        and var.default_value is None
        and var.data_type != DataType.CATEGORICAL
    ]


_DOMAIN_KEYS = {DataType.CATEGORICAL: "categories", DataType.DISCRETE: "choices"}
"""The TOML key listing the values of each type that has a list of them."""


def check_variable_type_settings(parsed: TomlProblemDefinition) -> list[Diagnostic]:
    """Check that each variable's settings fit its data_type.

    A categorical variable takes a list of category labels and a label as its
    default, like GEMSEO's ``add_categorical_variable``. A discrete one takes a
    list of numbers and a number, like ``add_discrete_variable``. Both have a
    single component and no bounds. The other types take numbers and no list of
    values. GEMSEO itself checks the discrete choices and default.
    """
    errors: list[Diagnostic] = []

    def error(index: int, key: str, message: str) -> None:
        """Record an error about the setting ``key`` of variable ``index``."""
        errors.append(
            Diagnostic(
                DiagnosticCode.INVALID_VARIABLE_SETTINGS,
                message,
                loc=toml_path("variables", index, key),
            )
        )

    for index, var in enumerate(parsed.variables):
        where = f"Variable {var.name!r}"
        for data_type, key in _DOMAIN_KEYS.items():
            if var.data_type != data_type and getattr(var, key) is not None:
                error(
                    index,
                    key,
                    f"{where}: {key} only apply to data_type {data_type.value!r}, "
                    f"not {var.data_type.value!r}.",
                )
        if var.data_type != DataType.CATEGORICAL and isinstance(var.default_value, str):
            error(
                index,
                "default_value",
                f"{where}: default_value {var.default_value!r} is a string, "
                f"which only a categorical variable takes.",
            )
        if var.data_type not in _DOMAIN_KEYS:
            continue
        kind = f"a {var.data_type.value} variable"
        domain_key = _DOMAIN_KEYS[var.data_type]
        if not getattr(var, domain_key):
            error(
                index,
                domain_key,
                f"{where}: {kind} needs a non-empty {domain_key} list.",
            )
        if var.dimension != 1:
            error(
                index,
                "dimension",
                f"{where}: {kind} has dimension 1, got {var.dimension}.",
            )
        for key, bound in (
            ("lower_bound", var.lower_bound),
            ("upper_bound", var.upper_bound),
        ):
            if bound is not None:
                error(index, key, f"{where}: {kind} takes no bounds.")
        if var.data_type != DataType.CATEGORICAL:
            continue
        categories = var.categories or []
        if len(set(categories)) != len(categories):
            error(index, "categories", f"{where}: categories contain duplicates.")
        elif any(label.endswith("\0") for label in categories):
            # GEMSEO stores the labels in a NumPy string array, which drops
            # trailing NUL characters, so such a label would turn into another.
            error(
                index,
                "categories",
                f"{where}: a category ends with a NUL character, which GEMSEO drops.",
            )
        if var.default_value is not None:
            if not isinstance(var.default_value, str):
                error(
                    index,
                    "default_value",
                    f"{where}: default_value must be one of the categories, "
                    f"got {var.default_value!r}.",
                )
            elif categories and var.default_value not in categories:
                error(
                    index,
                    "default_value",
                    f"{where}: default_value {var.default_value!r} is not one of "
                    f"the categories {categories}.",
                )
    return errors


def check_categorical_scenario_roles(
    parsed: TomlProblemDefinition,
) -> list[Diagnostic]:
    """Check that no objective, constraint or observable is categorical.

    GEMSEO can't evaluate a categorical objective or constraint, and a
    categorical observable breaks exporting the results to a dataset.
    """
    categorical = categorical_variable_names(parsed)
    errors = []
    for scenario_name, scenario in parsed.scenarios.items():
        roles = [
            ("objective", o.variable, ("objectives", i, "variable"))
            for i, o in enumerate(scenario.objectives)
        ]
        roles += [
            ("constraint", c.variable, ("constraints", i, "variable"))
            for i, c in enumerate(scenario.constraints)
        ]
        roles += [
            ("observable", name, ("observables", i))
            for i, name in enumerate(scenario.observables)
        ]
        errors.extend(
            Diagnostic(
                DiagnosticCode.CATEGORICAL_NOT_ALLOWED,
                f"Scenario {scenario_name!r}: {role} {name!r} is categorical; "
                f"only design variables and couplings can be categorical.",
                loc=toml_path("scenarios", scenario_name, *path),
            )
            for role, name, path in roles
            if name in categorical
        )
    return errors


def check_categorical_single_objective(
    parsed: TomlProblemDefinition,
) -> list[Diagnostic]:
    """Check that a scenario with a categorical design variable has one objective.

    GEMSEO can't compute the Pareto front of such a scenario, and
    ``OptimizationProblem.from_hdf`` computes it for a multi-objective problem,
    so the results could be written but never loaded back.
    """
    var_map = {v.name: v for v in parsed.variables}
    categorical_names = categorical_variable_names(parsed)
    errors = []
    for scenario_name, scenario in parsed.scenarios.items():
        categorical = [
            name for name in scenario.design_variables if name in categorical_names
        ]
        dimension = sum(
            var_map[o.variable].dimension
            for o in scenario.objectives
            if o.variable in var_map
        )
        if categorical and dimension > 1:
            errors.append(
                Diagnostic(
                    DiagnosticCode.CATEGORICAL_MULTI_OBJECTIVE,
                    f"Scenario {scenario_name!r}: categorical design variables "
                    f"{categorical} can't go with several objectives or a vector "
                    f"objective; GEMSEO can't compute the Pareto front of such a "
                    f"problem, so its results can't be loaded back.",
                    loc=toml_path("scenarios", scenario_name, "objectives"),
                )
            )
    return errors


def check_sampled_scenario_bounds(
    parsed: TomlProblemDefinition,
) -> list[Diagnostic]:
    """Warn about unbounded design variables in a scenario scaffolded with a DOE.

    The scaffolded executor samples a scenario without an objective, or with a
    design variable of one of the ``SAMPLED_DATA_TYPES``, with LHS, which refuses
    a design space with an unbounded component. It's a warning because the user
    can replace LHS, for example with ``CustomDOE``, which needs no bounds.
    """
    var_map = {v.name: v for v in parsed.variables}
    warnings = []
    for scenario_name, scenario in parsed.scenarios.items():
        variables = [var_map[n] for n in scenario.design_variables if n in var_map]
        sampled = [v.name for v in variables if v.data_type in SAMPLED_DATA_TYPES]
        unbounded = [
            v.name
            for v in variables
            # A type with a list of values is sampled from that list.
            if v.data_type not in _DOMAIN_KEYS and is_unbounded(v)
        ]
        if scenario.objectives:
            reason = (
                f"because of its categorical, discrete or integer design "
                f"variables {sampled}"
            )
        else:
            reason = "because it has no objective"
        if (sampled or not scenario.objectives) and unbounded:
            warnings.append(
                Diagnostic(
                    DiagnosticCode.UNBOUNDED_DOE_VARIABLE,
                    f"Scenario {scenario_name!r}: design variables {unbounded} "
                    f"lack a lower or an upper bound. gantry scaffolds this scenario "
                    f"with LHS, {reason}, and LHS can't sample an unbounded variable. "
                    f"Add the bounds, or replace LHS in the executor with CustomDOE "
                    f"and your own samples.",
                    loc=toml_path("scenarios", scenario_name, "design_variables"),
                )
            )
    return warnings
