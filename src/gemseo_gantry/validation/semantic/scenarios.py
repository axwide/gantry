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
from ._common import (
    resolve,
    resolve_formulation,
    root_scenario_names,
    scenario_has_sub,
    sub_scenario_names,
    tree_scenario_names,
)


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
    if parsed.scenarios and not root_scenario_names(parsed):
        return [
            Diagnostic(
                DiagnosticCode.NO_ROOT_SCENARIO,
                "No top-level scenario found: every scenario is nested under "
                "another (a cycle)",
            )
        ]
    return []


def check_supported(parsed: TomlProblemDefinition) -> list[Diagnostic]:
    """Check for valid features that gantry doesn't support yet.

    IDF, nesting more than one level deep, a discipline used twice in one
    top-level scenario and the variable types gantry can't generate yet are
    valid, recognized inputs that aren't implemented. Each use gets its own
    diagnostic, located at the TOML entry that uses it.
    """
    unsupported: list[Diagnostic] = []

    def report(message: str, *loc: str | int) -> None:
        unsupported.append(
            Diagnostic(
                DiagnosticCode.UNSUPPORTED,
                message,
                loc=toml_path(*loc),
            )
        )

    for index, var in enumerate(parsed.variables):
        if var.data_type not in GENERATABLE_DATA_TYPES:
            report(
                f"Variable {var.name!r}: data_type {var.data_type.value!r} is not "
                "yet supported; gantry generates only real, integer, discrete and "
                "categorical variables",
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

    roots = root_scenario_names(parsed)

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

    # Within one top-level scenario, a discipline may be used only once: using
    # it in two of its scenarios (or twice in one) needs namespaces, which
    # gantry doesn't support yet. Separate top-level scenarios can share a
    # discipline, since each executor builds its own instances. Scenario
    # references (sub-scenarios) are excluded, however they are spelled. The
    # first use is fine, so each later one is reported where it appears; a
    # sub-scenario shared by several roots is reported once.
    reported: set[tuple[str, int]] = set()
    for root in roots:
        first_use: dict[str, tuple[str, str]] = {}
        for scenario_name in tree_scenario_names(parsed, root):
            for index, disc in enumerate(parsed.scenarios[scenario_name].disciplines):
                if resolve(parsed.scenarios, disc) is not None:
                    continue
                key = class_name(disc)
                if key not in first_use:
                    first_use[key] = (disc, scenario_name)
                    continue
                if (scenario_name, index) in reported:
                    continue
                reported.add((scenario_name, index))
                first_disc, first_scenario = first_use[key]
                report(
                    f"Discipline {first_disc!r} is already used by scenario "
                    f"{first_scenario!r} in top-level scenario {root!r}; a "
                    "discipline may only be used once per top-level scenario",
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
        if not objectives:
            violations.append(
                Diagnostic(
                    DiagnosticCode.SUB_SCENARIO_WITHOUT_OBJECTIVE,
                    f"Scenario {name!r} is a sub-scenario without an objective; "
                    f"only a root scenario can leave it out, to be sampled "
                    f"instead of optimized.",
                    loc=toml_path("scenarios", name),
                )
            )
            continue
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


def check_sampling_only_scenarios(parsed: TomlProblemDefinition) -> list[Diagnostic]:
    """Check that a root scenario without objectives has something to sample.

    Such a scenario is generated as GEMSEO's ``EvaluationScenario``, which takes
    no constraints and, only once it runs, refuses to sample nothing. These
    errors also catch an objective left out by mistake. Sub-scenarios are left
    to :func:`check_sub_scenario_single_objective`.
    """
    violations = []
    for name in root_scenario_names(parsed):
        scenario = parsed.scenarios[name]
        if scenario.objectives:
            continue
        if scenario.constraints:
            violations.append(
                Diagnostic(
                    DiagnosticCode.CONSTRAINT_WITHOUT_OBJECTIVE,
                    f"Scenario {name!r} has constraints but no objective. Add an "
                    f"objective to optimize, or list the constrained variables "
                    f"under observables to only sample them.",
                    loc=toml_path("scenarios", name, "constraints"),
                )
            )
        elif not scenario.observables:
            violations.append(
                Diagnostic(
                    DiagnosticCode.NO_OBJECTIVE_OR_OBSERVABLE,
                    f"Scenario {name!r} has no objective and no observables. Add "
                    f"an objective to optimize, or observables to sample.",
                    loc=toml_path("scenarios", name),
                )
            )
    return violations


def check_sampled_without_objective(
    parsed: TomlProblemDefinition,
) -> list[Diagnostic]:
    """Warn about root scenarios that are sampled because they have no objective.

    They are valid, but the objective may have been forgotten, and the scenario
    then silently generates different code. The ones that can't be sampled are
    errors, see :func:`check_sampling_only_scenarios`.
    """
    return [
        Diagnostic(
            DiagnosticCode.NO_OBJECTIVE,
            f"Scenario {name!r} has no objective, so gantry generates an "
            f"EvaluationScenario, which samples the observables with a design of "
            f"experiments (DOE) instead of optimizing. Add an objective if you "
            f"want to optimize.",
            loc=toml_path("scenarios", name),
        )
        for name in root_scenario_names(parsed)
        if not (scenario := parsed.scenarios[name]).objectives
        and scenario.observables
        and not scenario.constraints
    ]
