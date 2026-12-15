"""Check a parsed problem by building it in GEMSEO, without running anything.

GEMSEO validates a lot while a design space or a scenario is built: bounds,
sizes and default values, that the objectives, constraints and observables are
outputs, and that no function name is used twice. Rather than repeat those
rules, gantry builds the problem from placeholder disciplines whose inputs and
outputs come from the TOML, and reports what GEMSEO raises, prefixed with the
TOML entry it came from and located at that entry.

The problem's formulation settings live in the user's code, so scenarios are
built with GEMSEO's default settings. Objectives and constraints are added the
way the generated scenario code adds them.
"""

from __future__ import annotations

import logging
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any, cast

from gemseo import create_design_space
from gemseo.formulation.factory import mdo_formulation_factory
from gemseo.scenario import MDOScenario
from gemseo.space import DesignSpace
from gemseo.util.discipline import DummyDiscipline
from pydantic import ValidationError

from ..diagnostics import Diagnostic, DiagnosticCode, toml_path
from ..model.data_model import ADD_VARIABLE_METHODS, Constraint, DataType
from ..parser.toml_data_model import TomlProblemDefinition, TomlScenario
from .semantic import resolve, resolve_formulation, root_scenario_names


@dataclass
class _Report:
    errors: list[Diagnostic] = field(default_factory=list)
    warnings: list[Diagnostic] = field(default_factory=list)


def _message(exc: Exception) -> str:
    """Return the readable part of an error GEMSEO raised."""
    if isinstance(exc, ValidationError):
        return "; ".join(
            e["msg"].removeprefix("Value error, ")
            for e in exc.errors(include_url=False)
        )
    return str(exc)


@contextmanager
def _quiet_gemseo() -> Iterator[None]:
    """Silence GEMSEO's log while the throwaway problem is built."""
    logger = logging.getLogger("gemseo")
    level = logger.level
    logger.setLevel(logging.ERROR)
    try:
        yield
    finally:
        logger.setLevel(level)


def _variable_space(parsed: TomlProblemDefinition, report: _Report) -> DesignSpace:
    """Add every variable to one design space, so GEMSEO checks them all.

    Bounds and defaults are checked for every variable, not only the design
    variables, so that turning a variable into a design variable later doesn't
    surface new errors.
    """
    space = create_design_space()
    for index, var in enumerate(parsed.variables):
        if var.data_type == DataType.CATEGORICAL:
            # The semantic checks already vetted the categories and the default,
            # and a categorical variable has no size or bounds.
            space.add_categorical_variable(
                var.name,
                var.categories or [],
                value=cast("str | None", var.default_value),
            )
            continue
        # The same method the generated design space calls for this type.
        add_variable = getattr(space, ADD_VARIABLE_METHODS[var.data_type])
        settings = {
            name: value
            for name, value in (
                ("lower_bound", var.lower_bound),
                ("upper_bound", var.upper_bound),
                ("value", var.default_value),
            )
            if value is not None
        }
        try:
            add_variable(var.name, size=var.dimension, **settings)
        except (ValueError, TypeError) as exc:
            report.errors.append(
                Diagnostic(
                    DiagnosticCode.REJECTED_VARIABLE,
                    f"Variable {var.name!r}: {_message(exc)}",
                    loc=toml_path("variables", index),
                )
            )
            # A stand-in without the rejected bounds and default, so the
            # scenarios using the variable still get built and checked.
            add_variable(var.name, size=var.dimension)
    return space


class _ScenarioBuilder:
    """Build each scenario once, sub-scenarios before the scenarios nesting them."""

    def __init__(
        self, parsed: TomlProblemDefinition, space: DesignSpace, report: _Report
    ) -> None:
        self._parsed = parsed
        self._space = space
        self._report = report
        self._disciplines = {
            key: DummyDiscipline(
                key, input_names=disc.inputs, output_names=disc.outputs
            )
            for key, disc in parsed.disciplines.items()
        }
        self._built: dict[str, MDOScenario | None] = {}

    def build(self, key: str) -> MDOScenario | None:
        """Return the scenario, or None if it or one of its sub-scenarios failed."""
        if key not in self._built:
            # Marking it first also stops a nesting cycle from recursing forever.
            self._built[key] = None
            self._built[key] = self._build(key, self._parsed.scenarios[key])
        return self._built[key]

    def _sub_scenario_outputs(self, scenario: TomlScenario) -> set[str] | None:
        """Return what the sub-scenarios' disciplines compute, or None without any.

        Mirrors `ProblemDefinition.sub_scenario_outputs_of`, on the TOML keys.
        """
        subs = [
            self._parsed.scenarios[key]
            for ref in scenario.disciplines
            if (key := resolve(self._parsed.scenarios, ref)) is not None
        ]
        if not subs:
            return None
        return {
            output
            for sub in subs
            for ref in sub.disciplines
            if (key := resolve(self._parsed.disciplines, ref)) is not None
            for output in self._parsed.disciplines[key].outputs
        }

    def _check_design_space(
        self, key: str, scenario: TomlScenario, built: MDOScenario
    ) -> None:
        """Report the design variables GEMSEO dropped while building the scenario.

        A formulation removes a design variable that none of the scenario's
        disciplines takes, and a bilevel one also removes those its sub-scenarios
        optimize. GEMSEO only logs this, then refuses to run a scenario left with
        no design variable at all.
        """
        kept = set(built.formulation.problem.input_space)
        # What each sub-scenario kept, not what it declares: a variable that the
        # sub-scenario drops too isn't one it optimizes.
        sub_owners = {
            name: sub_key
            for ref in scenario.disciplines
            if (sub_key := resolve(self._parsed.scenarios, ref)) is not None
            and (sub := self._built.get(sub_key)) is not None
            for name in sub.formulation.problem.input_space
        }
        for index, name in enumerate(scenario.design_variables):
            if name in kept:
                continue
            reason = (
                f"sub-scenario {sub_owners[name]!r} optimizes it"
                if name in sub_owners
                else "none of the scenario's disciplines takes it as an input"
            )
            self._report.warnings.append(
                Diagnostic(
                    DiagnosticCode.DROPPED_DESIGN_VARIABLE,
                    f"Scenario {key!r}: GEMSEO drops design variable {name!r}, "
                    f"since {reason}",
                    loc=toml_path("scenarios", key, "design_variables", index),
                )
            )
        if scenario.design_variables and not kept:
            self._report.errors.append(
                Diagnostic(
                    DiagnosticCode.EMPTY_DESIGN_SPACE,
                    f"Scenario {key!r}: no design variable is left once GEMSEO "
                    "builds it, so it can't run",
                    loc=toml_path("scenarios", key, "design_variables"),
                )
            )

    def _build(self, key: str, scenario: TomlScenario) -> MDOScenario | None:
        members: list[DummyDiscipline | MDOScenario] = []
        for ref in scenario.disciplines:
            if (sub_key := resolve(self._parsed.scenarios, ref)) is not None:
                sub = self.build(sub_key)
                if sub is None:
                    # The sub-scenario's own failure is already reported.
                    return None
                members.append(sub)
            elif (disc_key := resolve(self._parsed.disciplines, ref)) is not None:
                members.append(self._disciplines[disc_key])

        context = f"Scenario {key!r}"
        try:
            design_space = create_design_space()
            for name in scenario.design_variables:
                design_space.add_variables_from(self._space, name)
            formulation = resolve_formulation(self._parsed, scenario).value
            settings = mdo_formulation_factory.get_class(formulation).settings_class()
            built = MDOScenario(
                members,  # pyright: ignore[reportArgumentType]  # the formulation picks the sub-scenarios out of the discipline list at runtime
                design_space,
                name=key,
                formulation_settings=settings,
            )
        except (ValueError, TypeError, KeyError) as exc:
            self._report.errors.append(
                Diagnostic(
                    DiagnosticCode.REJECTED_SCENARIO,
                    f"{context}: {_message(exc)}",
                    loc=toml_path("scenarios", key),
                )
            )
            return None
        self._check_design_space(key, scenario, built)

        # As in the generated code: one add_objective per objective, which GEMSEO
        # stacks into a vector objective when there are several.
        objectives_ok = True
        for index, objective in enumerate(scenario.objectives):
            try:
                built.add_objective(objective.variable, minimize=not objective.maximize)
            except (ValueError, KeyError) as exc:
                objectives_ok = False
                self._report.errors.append(
                    Diagnostic(
                        DiagnosticCode.REJECTED_OBJECTIVE,
                        f"{context}, objective {objective.variable!r}: {_message(exc)}",
                        loc=toml_path("scenarios", key, "objectives", index),
                    )
                )
        if not objectives_ok:
            # A scenario without its objective would only fail again in its parent.
            return None

        sub_outputs = self._sub_scenario_outputs(scenario)
        for index, toml_constraint in enumerate(scenario.constraints):
            constraint = Constraint(**toml_constraint.model_dump())
            # As in the generated code: a constraint no sub-scenario computes
            # stays at this level, where a bilevel formulation would otherwise
            # fail to hand it down.
            placement: dict[str, Any] = (
                {"apply_to_sub_level": False}
                if sub_outputs is not None and constraint.variable not in sub_outputs
                else {}
            )
            try:
                built.add_constraint(
                    constraint.variable,
                    constraint_type=constraint.constraint_type,  # pyright: ignore[reportArgumentType]  # GEMSEO accepts the string literal at runtime
                    value=constraint.value,
                    positive=constraint.positive,
                    **placement,
                )
            except ValueError as exc:
                self._report.errors.append(
                    Diagnostic(
                        DiagnosticCode.REJECTED_CONSTRAINT,
                        f"{context}, constraint {constraint.variable!r}: "
                        f"{_message(exc)}",
                        loc=toml_path("scenarios", key, "constraints", index),
                    )
                )
        for index, observable in enumerate(scenario.observables):
            try:
                built.add_observable(observable)
            except ValueError as exc:
                self._report.errors.append(
                    Diagnostic(
                        DiagnosticCode.REJECTED_OBSERVABLE,
                        f"{context}, observable {observable!r}: {_message(exc)}",
                        loc=toml_path("scenarios", key, "observables", index),
                    )
                )
        return built


def run_all(
    parsed: TomlProblemDefinition,
) -> tuple[list[Diagnostic], list[Diagnostic]]:
    """Build the problem in GEMSEO and report what GEMSEO rejects.

    Run this only once the semantic checks pass: it relies on every reference
    between TOML entries resolving.

    Args:
        parsed: The parsed TOML problem definition.

    Returns:
        The errors and the warnings, each naming the TOML entry it comes from.
    """
    report = _Report()
    with _quiet_gemseo():
        space = _variable_space(parsed, report)
        # Each top-level scenario gets its own disciplines and sub-scenarios, as
        # in its executor: a bilevel formulation hands constraints down to its
        # sub-scenarios, so a sub-scenario shared between two builds would
        # collect both parents' constraints.
        for root in root_scenario_names(parsed):
            _ScenarioBuilder(parsed, space, report).build(root)
    # A sub-scenario shared by several top-level scenarios reports its own
    # problems once per build.
    return _unique(report.errors), _unique(report.warnings)


def _unique(diagnostics: list[Diagnostic]) -> list[Diagnostic]:
    """Drop repeated diagnostics, keeping the first of each."""
    unique: list[Diagnostic] = []
    for diagnostic in diagnostics:
        if diagnostic not in unique:
            unique.append(diagnostic)
    return unique
