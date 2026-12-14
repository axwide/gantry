"""Checks on scenario nesting, formulations, objectives and what gantry supports."""

from __future__ import annotations

from ...diagnostics import Diagnostic, DiagnosticCode, toml_path
from ...model.data_model import (
    BILEVEL_FORMULATIONS,
    GENERATABLE_DATA_TYPES,
    FormulationType,
)
from ...parser.toml_data_model import TomlProblemDefinition
from ...parser.utils import class_name
from ._common import resolve, resolve_formulation, scenario_has_sub, sub_scenario_names


def check_nesting_formulation(parsed: TomlProblemDefinition) -> list[Diagnostic]:
    """Validate that nesting and formulation type are consistent.

    A scenario containing sub-scenarios must use a bilevel formulation.
    A scenario using a bilevel formulation must contain at least one sub-scenario.
    """
    violations: list[Diagnostic] = []
    for name, scenario in parsed.scenarios.items():
        has_sub = scenario_has_sub(parsed, scenario)
        formulation = resolve_formulation(parsed, scenario)
        loc = toml_path("scenarios", name)
        if has_sub and formulation not in BILEVEL_FORMULATIONS:
            violations.append(
                Diagnostic(
                    DiagnosticCode.FORMULATION_MISMATCH,
                    f"Scenario {name!r} contains sub-scenarios but uses formulation "
                    f"{formulation.value!r}; nested scenarios require 'BiLevel' or "
                    f"'BiLevelBCD'",
                    loc=loc,
                )
            )
        if not has_sub and formulation in BILEVEL_FORMULATIONS:
            violations.append(
                Diagnostic(
                    DiagnosticCode.FORMULATION_MISMATCH,
                    f"Scenario {name!r} uses bilevel formulation "
                    f"{formulation.value!r} but has no sub-scenarios; "
                    f"'BiLevel'/'BiLevelBCD' require at least one nested scenario",
                    loc=loc,
                )
            )
    return violations


def check_root_exists(parsed: TomlProblemDefinition) -> list[Diagnostic]:
    """Check that at least one root scenario exists.

    A root scenario is one that is not nested under any other scenario. If all
    scenarios are nested (e.g., due to a cycle), there is no root and the
    problem definition is invalid.
    """
    if not parsed.scenarios:
        return []
    subs = sub_scenario_names(parsed)
    roots = [name for name in parsed.scenarios if name not in subs]
    if not roots:
        return [
            Diagnostic(
                DiagnosticCode.NO_ROOT_SCENARIO,
                "No root scenario found: every scenario is nested under another "
                "(a cycle); exactly one top-level scenario is required",
            )
        ]
    return []


def assert_supported(parsed: TomlProblemDefinition) -> None:
    """Raise NotImplementedError for recognized-but-unsupported features.

    This runs in the semantic step, before generation. IDF, multi-root,
    nesting more than one level deep and the variable types gantry can't
    generate yet are valid, recognized inputs that are not yet implemented.
    """
    for var in parsed.variables:
        if var.data_type not in GENERATABLE_DATA_TYPES:
            raise NotImplementedError(
                f"Variable {var.name!r}: data_type {var.data_type.value!r} is not "
                "yet supported; gantry generates only real, integer and categorical "
                "variables"
            )
    for name, scenario in parsed.scenarios.items():
        if resolve_formulation(parsed, scenario) == FormulationType.IDF:
            raise NotImplementedError(
                f"Scenario {name!r}: IDF formulation is not yet supported"
            )

    subs = sub_scenario_names(parsed)
    roots = sorted(name for name in parsed.scenarios if name not in subs)
    if len(roots) > 1:
        raise NotImplementedError(
            f"Multiple root scenarios are not yet supported: found {roots}; "
            f"define a single top-level scenario"
        )

    # GEMSEO 7's bilevel formulations take scenarios one level deep: a scenario
    # nested in a sub-scenario crashes it while it builds the coupling structure.
    for root in roots:
        for ref in parsed.scenarios[root].disciplines:
            sub = resolve(parsed.scenarios, ref)
            if sub is not None and scenario_has_sub(parsed, parsed.scenarios[sub]):
                raise NotImplementedError(
                    f"Scenario {sub!r} is nested in {root!r} and nests scenarios "
                    f"itself; only one level of nesting is supported"
                )

    # A discipline may currently be instantiated only once across the whole
    # problem: the same discipline appearing in more than one scenario (or
    # twice in a single scenario) is not yet supported. Scenario references
    # (sub-scenarios) are excluded, however they are spelled.
    used_by: dict[str, list[str]] = {}
    display: dict[str, str] = {}
    for scenario_name, scenario in parsed.scenarios.items():
        for disc in scenario.disciplines:
            if resolve(parsed.scenarios, disc) is not None:
                continue
            key = class_name(disc)
            used_by.setdefault(key, []).append(scenario_name)
            display.setdefault(key, disc)
    for key, scenarios in used_by.items():
        if len(scenarios) > 1:
            raise NotImplementedError(
                f"Discipline {display[key]!r} is instantiated multiple times "
                f"(used by scenarios {sorted(set(scenarios))}); a discipline may "
                f"only be used once per problem"
            )


def check_sub_scenario_single_objective(
    parsed: TomlProblemDefinition,
) -> list[Diagnostic]:
    """Check that every sub-scenario has a single, scalar objective.

    GEMSEO builds and runs a multi-objective sub-scenario without complaint, but
    the bilevel formulation then passes up whichever design point the
    sub-optimizer left current, an arbitrary point on its Pareto front. A
    bilevel needs one answer from each sub-scenario, so only a root scenario may
    optimize several objectives, or a vector one.
    """
    var_map = {v.name: v for v in parsed.variables}
    violations = []
    for name in sorted(sub_scenario_names(parsed)):
        objectives = parsed.scenarios[name].objectives
        if len(objectives) > 1:
            violations.append(
                Diagnostic(
                    DiagnosticCode.MULTI_OBJECTIVE_SUB_SCENARIO,
                    f"Scenario {name!r} is a sub-scenario with "
                    f"{len(objectives)} objectives; only a root scenario can have "
                    f"more than one objective.",
                    loc=toml_path("scenarios", name, "objectives"),
                )
            )
            continue
        var = var_map.get(objectives[0].variable)
        if var is not None and var.dimension > 1:
            violations.append(
                Diagnostic(
                    DiagnosticCode.MULTI_OBJECTIVE_SUB_SCENARIO,
                    f"Scenario {name!r} is a sub-scenario whose objective "
                    f"{var.name!r} has dimension {var.dimension}; only a root "
                    f"scenario can have a vector objective.",
                    loc=toml_path("scenarios", name, "objectives", 0, "variable"),
                )
            )
    return violations
