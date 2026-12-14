"""Helpers the semantic checks share: resolving references, formulations and variable groups."""

from __future__ import annotations

import math
from collections.abc import Iterable, Iterator

from ...model.data_model import DataType, FormulationType
from ...parser.toml_data_model import (
    TomlProblemDefinition,
    TomlScenario,
    TomlVariable,
)
from ...parser.utils import class_name


def resolve(keys: Iterable[str], ref: str) -> str | None:
    """Return the TOML key that ``ref`` names, as the parser resolves it.

    A reference resolves to a key when both normalize to the same class name, so
    raw keys and class names both work, exactly as in the built problem.
    """
    by_name = {class_name(key): key for key in keys}
    return by_name.get(class_name(ref))


def scenario_has_sub(parsed: TomlProblemDefinition, scenario: TomlScenario) -> bool:
    """Check if a scenario contains any sub-scenarios.

    A scenario contains sub-scenarios if any of its disciplines references another
    scenario, resolved as the parser does.
    """
    return any(resolve(parsed.scenarios, disc) for disc in scenario.disciplines)


def resolve_formulation(
    parsed: TomlProblemDefinition, scenario: TomlScenario
) -> FormulationType:
    """Resolve the effective formulation type for a scenario.

    If the scenario explicitly specifies a formulation, use it. Otherwise, if it
    contains sub-scenarios, default to BiLevelBCD. Otherwise, default to MDF.
    """
    if scenario.formulation is not None:
        return scenario.formulation
    if scenario_has_sub(parsed, scenario):
        return FormulationType.BILEVEL_BCD
    return FormulationType.MDF


def sub_scenario_names(parsed: TomlProblemDefinition) -> set[str]:
    """Return the set of scenario names that are nested within other scenarios.

    A scenario name is considered nested if it appears in any scenario's disciplines
    list, resolved as the parser does. Returns their TOML keys.
    """
    return {
        key
        for scenario in parsed.scenarios.values()
        for disc in scenario.disciplines
        if (key := resolve(parsed.scenarios, disc)) is not None
    }


def root_scenario_names(parsed: TomlProblemDefinition) -> list[str]:
    """Return the TOML keys of the top-level scenarios, in TOML order.

    A top-level (root) scenario is one that no other scenario lists in its
    disciplines. Each one is a problem of its own, with its own executor.
    """
    subs = sub_scenario_names(parsed)
    return [name for name in parsed.scenarios if name not in subs]


def tree_scenario_names(parsed: TomlProblemDefinition, root: str) -> list[str]:
    """Return ``root`` and every scenario nested under it, each once."""
    names: list[str] = []
    pending = [root]
    while pending:
        name = pending.pop()
        if name in names:
            continue
        names.append(name)
        pending.extend(
            sub
            for ref in parsed.scenarios[name].disciplines
            if (sub := resolve(parsed.scenarios, ref)) is not None
        )
    return names


def indexed_design_variables(
    parsed: TomlProblemDefinition,
) -> Iterator[tuple[int, TomlVariable]]:
    """Yield (index, Variable) for each variable used as a design variable."""
    design_var_names: set[str] = set()
    for scenario in parsed.scenarios.values():
        design_var_names.update(scenario.design_variables)

    # Unknown design variables are caught by check_variable_refs.
    for index, var in enumerate(parsed.variables):
        if var.name in design_var_names:
            yield index, var


def per_component(value: float | list[float], dimension: int) -> list[float]:
    """Broadcast a scalar bound to every component; pass a list through."""
    return value if isinstance(value, list) else [value] * dimension


def categorical_variable_names(parsed: TomlProblemDefinition) -> set[str]:
    """Return the names of the categorical variables."""
    return {v.name for v in parsed.variables if v.data_type == DataType.CATEGORICAL}


def is_unbounded(var: TomlVariable) -> bool:
    """Return whether a component of a numeric variable lacks a finite bound."""
    for bound in (var.lower_bound, var.upper_bound):
        if bound is None:
            return True
        if not all(math.isfinite(b) for b in per_component(bound, var.dimension)):
            return True
    return False
