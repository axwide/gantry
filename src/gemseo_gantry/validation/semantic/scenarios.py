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


def check_supported(parsed: TomlProblemDefinition) -> list[Diagnostic]:
    """Check for valid features that gantry doesn't support yet.

    IDF, several root scenarios, nesting more than one level deep, a discipline
    used more than once and the variable types gantry can't generate yet are
    valid, recognized inputs that aren't implemented. Each use gets its own
    diagnostic, located at the TOML entry that uses it where there is one.
    """
    unsupported: list[Diagnostic] = []

    def report(message: str, *loc: str | int) -> None:
        unsupported.append(
            Diagnostic(
                DiagnosticCode.UNSUPPORTED,
                message,
                loc=toml_path(*loc) if loc else None,
            )
        )

    for index, var in enumerate(parsed.variables):
        if var.data_type not in GENERATABLE_DATA_TYPES:
            report(
                f"Variable {var.name!r}: data_type {var.data_type.value!r} is not "
                "yet supported; gantry generates only real, integer and categorical "
                "variables",
                "variables",
                index,
                "data_type",
            )
    for name, scenario in parsed.scenarios.items():
        if resolve_formulation(parsed, scenario) == FormulationType.IDF:
            report(
                f"Scenario {name!r}: IDF formulation is not yet supported",
                "scenarios",
                name,
                "formulation",
            )

    subs = sub_scenario_names(parsed)
    roots = sorted(name for name in parsed.scenarios if name not in subs)
    # Every root is equally at fault, so there's no single location.
    if len(roots) > 1:
        report(
            f"Multiple root scenarios are not yet supported: found {roots}; "
            f"define a single top-level scenario"
        )

    # GEMSEO 7's bilevel formulations take scenarios one level deep: a scenario
    # nested in a sub-scenario crashes it while it builds the coupling structure.
    for root in roots:
        for index, ref in enumerate(parsed.scenarios[root].disciplines):
            sub = resolve(parsed.scenarios, ref)
            if sub is not None and scenario_has_sub(parsed, parsed.scenarios[sub]):
                report(
                    f"Scenario {sub!r} is nested in {root!r} and nests scenarios "
                    f"itself; only one level of nesting is supported",
                    "scenarios",
                    root,
                    "disciplines",
                    index,
                )

    # A discipline may currently be instantiated only once across the whole
    # problem: the same discipline appearing in more than one scenario (or
    # twice in a single scenario) is not yet supported. Scenario references
    # (sub-scenarios) are excluded, however they are spelled. The first use is
    # fine, so each later one is reported where it appears.
    first_use: dict[str, tuple[str, str]] = {}
    for scenario_name, scenario in parsed.scenarios.items():
        for index, disc in enumerate(scenario.disciplines):
            if resolve(parsed.scenarios, disc) is not None:
                continue
            key = class_name(disc)
            if key not in first_use:
                first_use[key] = (disc, scenario_name)
                continue
            first_disc, first_scenario = first_use[key]
            report(
                f"Discipline {first_disc!r} is already used by scenario "
                f"{first_scenario!r}; a discipline may only be used once per problem",
                "scenarios",
                scenario_name,
                "disciplines",
                index,
            )
    return unsupported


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
