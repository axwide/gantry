"""Semantic checks on a parsed problem definition.

Each ``check_*`` function takes the parsed TOML and returns one diagnostic per
violation, each with the check's code and, when one TOML entry is at fault, its
location, or an empty list when the check passes. ``run_all`` decides which
checks are errors and which are warnings.

These are the checks GEMSEO can't make: references between TOML entries, names
that would clash in generated code, and rules gantry adds on top of GEMSEO.
Whatever GEMSEO validates itself when the problem is built, such as bounds,
default values and whether an objective is an output, is left to
:mod:`..gemseo_checks`, which runs once these pass.
"""

from __future__ import annotations

from ...diagnostics import Diagnostic
from ...parser.toml_data_model import TomlProblemDefinition
from ._common import resolve, resolve_formulation, root_scenario_names
from .names import (
    check_disjoint_discipline_scenario_names,
    check_duplicate_variable_names,
    check_executor_name_collisions,
    check_generatable_names,
    check_module_name_collisions,
    check_normalized_name_collisions,
)
from .references import (
    check_design_variable_not_output,
    check_discipline_inputs,
    check_discipline_outputs,
    check_double_outputs,
    check_orphan_variables,
    check_scenario_disciplines,
    check_variable_refs,
)
from .scenarios import (
    check_nesting_formulation,
    check_root_exists,
    check_sampled_without_objective,
    check_sampling_only_scenarios,
    check_sub_scenario_single_objective,
    check_supported,
)
from .variables import (
    check_categorical_scenario_roles,
    check_categorical_single_objective,
    check_design_variable_has_default,
    check_equal_bounds,
    check_sampled_scenario_bounds,
    check_variable_type_settings,
)

__all__ = [
    "check_categorical_scenario_roles",
    "check_categorical_single_objective",
    "check_design_variable_has_default",
    "check_design_variable_not_output",
    "check_discipline_inputs",
    "check_discipline_outputs",
    "check_disjoint_discipline_scenario_names",
    "check_double_outputs",
    "check_duplicate_variable_names",
    "check_equal_bounds",
    "check_executor_name_collisions",
    "check_generatable_names",
    "check_module_name_collisions",
    "check_nesting_formulation",
    "check_normalized_name_collisions",
    "check_orphan_variables",
    "check_root_exists",
    "check_sampled_scenario_bounds",
    "check_sampled_without_objective",
    "check_sampling_only_scenarios",
    "check_scenario_disciplines",
    "check_sub_scenario_single_objective",
    "check_supported",
    "check_variable_refs",
    "check_variable_type_settings",
    "resolve",
    "resolve_formulation",
    "root_scenario_names",
    "run_all",
]


def run_all(
    parsed: TomlProblemDefinition,
) -> tuple[list[Diagnostic], list[Diagnostic]]:
    """Run every semantic check.

    Args:
        parsed: The parsed TOML problem definition.

    Returns:
        The errors and the warnings.
    """
    # The other checks normalize names, which fails on names that can't become
    # identifiers, so report those alone.
    errors = check_generatable_names(parsed)
    if errors:
        return errors, []
    # The checks below, and the GEMSEO build after them, can trip over a
    # feature gantry doesn't support, so those are reported alone too.
    errors = check_supported(parsed)
    if errors:
        return errors, []
    warnings: list[Diagnostic] = []
    errors.extend(check_duplicate_variable_names(parsed))
    errors.extend(check_double_outputs(parsed))
    errors.extend(check_variable_refs(parsed))
    errors.extend(check_scenario_disciplines(parsed))
    errors.extend(check_design_variable_has_default(parsed))
    errors.extend(check_normalized_name_collisions(parsed))
    errors.extend(check_disjoint_discipline_scenario_names(parsed))
    errors.extend(check_module_name_collisions(parsed))
    errors.extend(check_executor_name_collisions(parsed))
    errors.extend(check_nesting_formulation(parsed))
    errors.extend(check_root_exists(parsed))
    errors.extend(check_sub_scenario_single_objective(parsed))
    errors.extend(check_sampling_only_scenarios(parsed))
    errors.extend(check_variable_type_settings(parsed))
    errors.extend(check_categorical_scenario_roles(parsed))
    errors.extend(check_categorical_single_objective(parsed))
    errors.extend(check_orphan_variables(parsed))
    errors.extend(check_discipline_inputs(parsed))
    errors.extend(check_design_variable_not_output(parsed))
    warnings.extend(check_discipline_outputs(parsed))
    warnings.extend(check_equal_bounds(parsed))
    warnings.extend(check_sampled_without_objective(parsed))
    warnings.extend(check_sampled_scenario_bounds(parsed))
    return errors, warnings
