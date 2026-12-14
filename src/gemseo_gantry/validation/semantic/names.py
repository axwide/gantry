"""Checks that every TOML name becomes generated identifiers and files that don't clash."""

from __future__ import annotations

from collections.abc import Callable

from slugify import slugify

from ...diagnostics import Diagnostic, DiagnosticCode, toml_path
from ...naming import constructor_name, executor_variables, lib_modules
from ...parser.toml_data_model import TomlProblemDefinition
from ...parser.utils import class_name, module_name, pascalify, variable_name
from ...reserved_names import (
    PYDANTIC_PROTECTED_PREFIXES,
    pydantic_reserved_names,
    template_reserved_names,
)
from ._common import root_scenario_names, tree_scenario_names


def check_generatable_names(parsed: TomlProblemDefinition) -> list[Diagnostic]:
    """Check that every name can become the identifiers gantry generates from it.

    A name with no letters or digits normalizes to nothing. A variable becomes a
    field of a pydantic grammar and of the generated IO classes, so it can't start
    with an underscore (as a leading digit makes it), use a name those classes
    already define, or reuse a ``BaseModel`` attribute or protected prefix.
    """
    violations = [
        Diagnostic(
            DiagnosticCode.UNGENERATABLE_NAME,
            f"{label} name {key!r} has no letters or digits, so it can't become a "
            "Python name",
            loc=toml_path(table, key),
        )
        for label, table, keys in (
            ("Discipline", "disciplines", parsed.disciplines),
            ("Scenario", "scenarios", parsed.scenarios),
        )
        for key in keys
        if not pascalify(key)
    ]
    # A reference is normalized like a name when it's resolved, so one with no
    # letters or digits can't name anything. One spelled exactly like a key is
    # left to that key's own error above.
    violations.extend(
        Diagnostic(
            DiagnosticCode.UNKNOWN_DISCIPLINE,
            f"Scenario {scenario_name!r} references {disc!r}, which has no "
            "letters or digits, so it can't name a discipline or scenario",
            loc=toml_path("scenarios", scenario_name, "disciplines", index),
        )
        for scenario_name, scenario in parsed.scenarios.items()
        for index, disc in enumerate(scenario.disciplines)
        if not pascalify(disc)
        and disc not in parsed.disciplines
        and disc not in parsed.scenarios
    )
    for index, variable in enumerate(parsed.variables):
        slug = slugify(variable.name, separator="_")
        loc = toml_path("variables", index, "name")
        if not slug:
            violations.append(
                Diagnostic(
                    DiagnosticCode.UNGENERATABLE_NAME,
                    f"Variable name {variable.name!r} has no letters or digits, so "
                    "it can't become a Python name",
                    loc=loc,
                )
            )
        elif slug[0].isdigit():
            violations.append(
                Diagnostic(
                    DiagnosticCode.UNGENERATABLE_NAME,
                    f"Variable {variable.name!r} starts with a digit, and its "
                    "grammar field can't start with the underscore gantry would "
                    "add; start the name with a letter",
                    loc=loc,
                )
            )
        elif slug in template_reserved_names():
            violations.append(
                Diagnostic(
                    DiagnosticCode.RESERVED_NAME,
                    f"Variable {variable.name!r} becomes {slug!r}, which the "
                    "generated grammar or IO classes already use; rename the "
                    "variable",
                    loc=loc,
                )
            )
        elif slug in pydantic_reserved_names() or slug.startswith(
            PYDANTIC_PROTECTED_PREFIXES
        ):
            violations.append(
                Diagnostic(
                    DiagnosticCode.RESERVED_NAME,
                    f"Variable {variable.name!r} becomes {slug!r}, which clashes "
                    "with pydantic's BaseModel attributes in the generated "
                    "grammar; rename the variable",
                    loc=loc,
                )
            )
    return violations


def check_duplicate_variable_names(parsed: TomlProblemDefinition) -> list[Diagnostic]:
    """Check that no variable name is declared twice."""
    seen: set[str] = set()
    violations = []
    for index, var in enumerate(parsed.variables):
        if var.name in seen:
            violations.append(
                Diagnostic(
                    DiagnosticCode.DUPLICATE_VARIABLE,
                    f"Duplicate variable name {var.name!r} in [[variables]] - "
                    f"each variable name must be unique.",
                    loc=toml_path("variables", index, "name"),
                )
            )
        seen.add(var.name)
    return violations


def check_normalized_name_collisions(
    parsed: TomlProblemDefinition,
) -> list[Diagnostic]:
    """Check that no two names become the same once turned into identifiers.

    Each collision is located at the later of the two names.
    """
    violations: list[Diagnostic] = []

    def _check(
        names: list[tuple[str, str]], normalize_fn: Callable[[str], str], label: str
    ) -> list[Diagnostic]:
        seen: dict[str, str] = {}
        result = []
        for name, loc in names:
            normalized = normalize_fn(name)
            # An exact repeat is reported by `check_duplicate_variable_names`.
            if seen.get(normalized) == name:
                continue
            if normalized in seen:
                result.append(
                    Diagnostic(
                        DiagnosticCode.NAME_COLLISION,
                        f"{label} names {seen[normalized]!r} and {name!r} "
                        f"both normalize to {normalized!r}",
                        loc=loc,
                    )
                )
            else:
                seen[normalized] = name
        return result

    for label, table, keys in (
        ("Discipline", "disciplines", parsed.disciplines),
        ("Scenario", "scenarios", parsed.scenarios),
    ):
        violations.extend(
            _check([(key, toml_path(table, key)) for key in keys], class_name, label)
        )
    variables = [
        (v.name, toml_path("variables", index, "name"))
        for index, v in enumerate(parsed.variables)
    ]
    violations.extend(_check(variables, variable_name, "Variable"))
    return violations


def check_module_name_collisions(parsed: TomlProblemDefinition) -> list[Diagnostic]:
    """Check that no two generated lib modules get the same file name.

    File names are snake_case, so names that are distinct as classes can still
    collide as files, e.g. a scenario ``DragBase`` and the base module of a
    discipline ``Drag``.
    """

    def _forms(key: str) -> tuple[str, str]:
        return class_name(key), module_name(key)

    disciplines = [_forms(key) for key in parsed.disciplines]
    scenarios = [_forms(key) for key in parsed.scenarios]
    origins: dict[str, list[str]] = {}
    for module, origin in lib_modules(disciplines, scenarios):
        origins.setdefault(module, []).append(origin)
    # Equal origins are two names that normalize to the same class name, which
    # `check_normalized_name_collisions` already reports.
    # Two entries are at fault, so there's no single location.
    return [
        Diagnostic(
            DiagnosticCode.MODULE_NAME_COLLISION,
            f"{' and '.join(sources)} both generate the module {module}.py; "
            "rename a discipline or scenario so that each file name is unique",
        )
        for module, sources in origins.items()
        if len(set(sources)) > 1
    ]


def check_executor_name_collisions(
    parsed: TomlProblemDefinition,
) -> list[Diagnostic]:
    """Check that every name in each generated executor means one thing.

    The executor names a scenario's variables after its module and imports each
    scenario's ``construct_<module>`` function. So a scenario ``ConstructRoot``
    next to a scenario ``Root`` would make ``construct_root`` a variable, and
    scenarios ``X`` and ``XFormulation`` would both use ``x_formulation``. Each
    top-level scenario has an executor of its own, holding only the scenarios
    nested under it, so only scenarios of the same top-level scenario can clash.
    """
    modules = {key: module_name(key) for key in parsed.scenarios}
    violations: list[Diagnostic] = []
    for root in root_scenario_names(parsed):
        tree = tree_scenario_names(parsed, root)
        owners = {constructor_name(modules[key]): key for key in tree}
        for key in tree:
            for var in executor_variables(modules[key]):
                other = owners.setdefault(var, key)
                if other == key:
                    continue
                violation = Diagnostic(
                    DiagnosticCode.EXECUTOR_NAME_COLLISION,
                    f"Scenarios {key!r} and {other!r} clash in the generated "
                    f"executor: both need the name {var}; rename one of them",
                    loc=toml_path("scenarios", key),
                )
                # Two top-level scenarios can share the clashing sub-scenarios.
                if violation not in violations:
                    violations.append(violation)
    return violations


def check_disjoint_discipline_scenario_names(
    parsed: TomlProblemDefinition,
) -> list[Diagnostic]:
    """Discipline and scenario names must not collide after normalization.

    Nesting resolves a name in a scenario's ``disciplines`` against the union of
    discipline and scenario names, so a shared name would be ambiguous.
    """
    disc_by_norm = {class_name(name): name for name in parsed.disciplines}
    violations: list[Diagnostic] = []
    for scenario_name in parsed.scenarios:
        norm = class_name(scenario_name)
        if norm in disc_by_norm:
            violations.append(
                Diagnostic(
                    DiagnosticCode.NAME_COLLISION,
                    f"Scenario {scenario_name!r} and discipline "
                    f"{disc_by_norm[norm]!r} both normalize to {norm!r}; "
                    f"discipline and scenario names must be distinct",
                    loc=toml_path("scenarios", scenario_name),
                )
            )
    return violations
