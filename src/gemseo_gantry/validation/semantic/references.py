"""Checks on how disciplines, scenarios and variables reference each other."""

from __future__ import annotations

import difflib

from ...diagnostics import Diagnostic, DiagnosticCode, toml_path
from ...parser.toml_data_model import TomlProblemDefinition
from ._common import resolve


def check_double_outputs(parsed: TomlProblemDefinition) -> list[Diagnostic]:
    """Check that no variable is output by more than one discipline."""
    output_by: dict[str, list[str]] = {}
    for disc_name, disc in parsed.disciplines.items():
        for var in disc.outputs:
            output_by.setdefault(var, []).append(disc_name)
    # Several disciplines are at fault, so there's no single location.
    return [
        Diagnostic(
            DiagnosticCode.DUPLICATE_OUTPUT,
            f"Variable {var!r} is output by multiple disciplines: "
            f"{', '.join(producers)}",
        )
        for var, producers in output_by.items()
        if len(producers) > 1
    ]


def check_variable_refs(parsed: TomlProblemDefinition) -> list[Diagnostic]:
    """Check that disciplines and scenarios only reference declared variables."""
    known = {v.name for v in parsed.variables}
    violations = []

    def _check(name: str, context: str, *loc: str | int) -> None:
        if name in known:
            return
        suggestions = difflib.get_close_matches(name, known, n=1)
        msg = f"{context} references unknown variable {name!r}"
        if suggestions:
            msg += f" (did you mean {suggestions[0]!r}?)"
        violations.append(
            Diagnostic(DiagnosticCode.UNKNOWN_VARIABLE, msg, loc=toml_path(*loc))
        )

    for disc_name, disc in parsed.disciplines.items():
        ctx = f"Discipline {disc_name!r}"
        # A name the discipline both reads and writes is reported once.
        seen: set[str] = set()
        for field in ("inputs", "outputs"):
            for index, var in enumerate(getattr(disc, field)):
                if var not in seen:
                    seen.add(var)
                    _check(var, ctx, "disciplines", disc_name, field, index)

    for scenario_name, scenario in parsed.scenarios.items():
        ctx = f"Scenario {scenario_name!r}"
        at = ("scenarios", scenario_name)
        for index, var in enumerate(scenario.design_variables):
            _check(var, ctx, *at, "design_variables", index)
        for index, objective in enumerate(scenario.objectives):
            _check(objective.variable, ctx, *at, "objectives", index, "variable")
        for index, constraint in enumerate(scenario.constraints):
            _check(constraint.variable, ctx, *at, "constraints", index, "variable")
        for index, var in enumerate(scenario.observables):
            _check(var, ctx, *at, "observables", index)

    return violations


def check_scenario_disciplines(parsed: TomlProblemDefinition) -> list[Diagnostic]:
    """Check that scenarios only list known disciplines or scenarios."""
    # Resolve references exactly as the parser does, so that a reference
    # accepted here always resolves when the problem is built.
    known = [*parsed.disciplines, *parsed.scenarios]
    return [
        Diagnostic(
            DiagnosticCode.UNKNOWN_DISCIPLINE,
            f"Scenario {scenario_name!r} references unknown discipline {disc!r}",
            loc=toml_path("scenarios", scenario_name, "disciplines", index),
        )
        for scenario_name, scenario in parsed.scenarios.items()
        for index, disc in enumerate(scenario.disciplines)
        if resolve(known, disc) is None
    ]


def check_orphan_variables(parsed: TomlProblemDefinition) -> list[Diagnostic]:
    """Check that every declared variable is used somewhere."""
    referenced: set[str] = set()
    for disc in parsed.disciplines.values():
        referenced.update(disc.inputs)
        referenced.update(disc.outputs)
    for scenario in parsed.scenarios.values():
        referenced.update(scenario.design_variables)
        referenced.update(objective.variable for objective in scenario.objectives)
        for constraint in scenario.constraints:
            referenced.add(constraint.variable)
        referenced.update(scenario.observables)

    return [
        Diagnostic(
            DiagnosticCode.UNUSED_VARIABLE,
            f"Variable {var.name!r} is declared in [[variables]] but never "
            f"referenced by any discipline or scenario.",
            loc=toml_path("variables", index),
        )
        for index, var in enumerate(parsed.variables)
        if var.name not in referenced
    ]


def check_discipline_inputs(parsed: TomlProblemDefinition) -> list[Diagnostic]:
    """Check that every discipline has at least one input."""
    return [
        Diagnostic(
            DiagnosticCode.DISCIPLINE_WITHOUT_INPUTS,
            f"Discipline {disc_name!r} has no inputs - "
            f"a discipline must declare at least one input.",
            loc=toml_path("disciplines", disc_name),
        )
        for disc_name, disc in parsed.disciplines.items()
        if not disc.inputs
    ]


def check_discipline_outputs(parsed: TomlProblemDefinition) -> list[Diagnostic]:
    """Warn about disciplines with no outputs."""
    return [
        Diagnostic(
            DiagnosticCode.DISCIPLINE_WITHOUT_OUTPUTS,
            f"Discipline {disc_name!r} has no outputs - it produces nothing that "
            f"other disciplines or the scenario can consume. This may be a "
            f"mistake.",
            loc=toml_path("disciplines", disc_name),
        )
        for disc_name, disc in parsed.disciplines.items()
        if not disc.outputs
    ]


def check_missing_units(parsed: TomlProblemDefinition) -> list[Diagnostic]:
    """Warn about variables with no unit."""
    return [
        Diagnostic(
            DiagnosticCode.MISSING_UNIT,
            f"Variable {var.name!r} has no unit defined - units improve the "
            f"generated documentation. Set unit to an empty string to suppress "
            f"this warning.",
            loc=toml_path("variables", index),
        )
        for index, var in enumerate(parsed.variables)
        if var.unit is None
    ]


def check_design_variable_not_output(
    parsed: TomlProblemDefinition,
) -> list[Diagnostic]:
    """Check that no design variable is computed by a discipline of its scenario."""
    return [
        Diagnostic(
            DiagnosticCode.DESIGN_VARIABLE_IS_OUTPUT,
            f"Scenario {scenario_name!r}: design variable {dv!r} is also "
            f"an output of discipline {disc_name!r} - a design variable "
            f"cannot be computed by a discipline.",
            loc=toml_path("scenarios", scenario_name, "design_variables", index),
        )
        for scenario_name, scenario in parsed.scenarios.items()
        for ref in scenario.disciplines
        if (disc_name := resolve(parsed.disciplines, ref)) is not None
        for index, dv in enumerate(scenario.design_variables)
        if dv in parsed.disciplines[disc_name].outputs
    ]
