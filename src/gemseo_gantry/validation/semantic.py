"""Semantic checks on a parsed problem definition.

Each ``check_*`` function takes the parsed TOML and returns one diagnostic per
violation, each with the check's code and, when one TOML entry is at fault, its
location, or an empty list when the check passes. ``run_all`` decides which
checks are errors and which are warnings.

These are the checks GEMSEO can't make: references between TOML entries, names
that would clash in generated code, and rules gantry adds on top of GEMSEO.
Whatever GEMSEO validates itself when the problem is built, such as bounds,
default values and whether an objective is an output, is left to
:mod:`.gemseo_checks`, which runs once these pass.
"""

from __future__ import annotations

import difflib
import math
from collections.abc import Iterable

from slugify import slugify

from ..diagnostics import Diagnostic, DiagnosticCode, toml_path
from ..model.data_model import (
    BILEVEL_FORMULATIONS,
    GENERATABLE_DATA_TYPES,
    DataType,
    FormulationType,
)
from ..naming import (
    constructor_name,
    executor_variables,
    lib_modules,
)
from ..parser.toml_data_model import TomlProblemDefinition, TomlVariable
from ..parser.utils import pascalify, sanitize_identifier, snakify
from ..reserved_names import (
    PYDANTIC_PROTECTED_PREFIXES,
    pydantic_reserved_names,
    template_reserved_names,
)


def _normalize(name: str) -> str:
    """Normalize a discipline or scenario name the way the parser does."""
    return sanitize_identifier(pascalify(name))


def resolve(keys: Iterable[str], ref: str) -> str | None:
    """Return the TOML key that ``ref`` names, as the parser resolves it.

    A reference resolves to a key when both normalize to the same class name, so
    raw keys and class names both work, exactly as in the built problem.
    """
    by_name = {_normalize(key): key for key in keys}
    return by_name.get(_normalize(ref))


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


def check_normalized_name_collisions(
    parsed: TomlProblemDefinition,
) -> list[Diagnostic]:
    """Check that no two names become the same once turned into identifiers.

    Each collision is located at the later of the two names.
    """
    violations: list[Diagnostic] = []

    def _check(
        names: list[tuple[str, str]], normalize_fn, label: str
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

    def _pascal(name: str) -> str:
        return _normalize(name)

    def _slug(name: str) -> str:
        return sanitize_identifier(slugify(name, separator="_"))

    for label, table, keys in (
        ("Discipline", "disciplines", parsed.disciplines),
        ("Scenario", "scenarios", parsed.scenarios),
    ):
        violations.extend(
            _check([(key, toml_path(table, key)) for key in keys], _pascal, label)
        )
    variables = [
        (v.name, toml_path("variables", index, "name"))
        for index, v in enumerate(parsed.variables)
    ]
    violations.extend(_check(variables, _slug, "Variable"))
    return violations


def check_module_name_collisions(parsed: TomlProblemDefinition) -> list[Diagnostic]:
    """Check that no two generated lib modules get the same file name.

    File names are snake_case, so names that are distinct as classes can still
    collide as files, e.g. a scenario ``DragBase`` and the base module of a
    discipline ``Drag``.
    """

    def _forms(key: str) -> tuple[str, str]:
        return _normalize(key), sanitize_identifier(snakify(key))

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
    modules = {key: sanitize_identifier(snakify(key)) for key in parsed.scenarios}
    violations: list[Diagnostic] = []
    for root in root_scenario_names(parsed):
        tree = _tree_scenario_names(parsed, root)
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


def _scenario_has_sub(parsed: TomlProblemDefinition, scenario) -> bool:
    """Check if a scenario contains any sub-scenarios.

    A scenario contains sub-scenarios if any of its disciplines references another
    scenario, resolved as the parser does.
    """
    return any(resolve(parsed.scenarios, disc) for disc in scenario.disciplines)


def resolve_formulation(parsed: TomlProblemDefinition, scenario) -> FormulationType:
    """Resolve the effective formulation type for a scenario.

    If the scenario explicitly specifies a formulation, use it. Otherwise, if it
    contains sub-scenarios, default to BiLevelBCD. Otherwise, default to MDF.
    """
    if scenario.formulation is not None:
        return scenario.formulation
    if _scenario_has_sub(parsed, scenario):
        return FormulationType.BILEVEL_BCD
    return FormulationType.MDF


def check_nesting_formulation(parsed: TomlProblemDefinition) -> list[Diagnostic]:
    """Validate that nesting and formulation type are consistent.

    A scenario containing sub-scenarios must use a bilevel formulation.
    A scenario using a bilevel formulation must contain at least one sub-scenario.
    """
    violations: list[Diagnostic] = []
    for name, scenario in parsed.scenarios.items():
        has_sub = _scenario_has_sub(parsed, scenario)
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


def check_disjoint_discipline_scenario_names(
    parsed: TomlProblemDefinition,
) -> list[Diagnostic]:
    """Discipline and scenario names must not collide after normalization.

    Nesting resolves a name in a scenario's ``disciplines`` against the union of
    discipline and scenario names, so a shared name would be ambiguous.
    """
    disc_by_norm = {_normalize(name): name for name in parsed.disciplines}
    violations: list[Diagnostic] = []
    for scenario_name in parsed.scenarios:
        norm = _normalize(scenario_name)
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


def _sub_scenario_names(parsed: TomlProblemDefinition) -> set[str]:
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
    subs = _sub_scenario_names(parsed)
    return [name for name in parsed.scenarios if name not in subs]


def _tree_scenario_names(parsed: TomlProblemDefinition, root: str) -> list[str]:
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


def assert_supported(parsed: TomlProblemDefinition) -> None:
    """Raise NotImplementedError for recognized-but-unsupported features.

    This runs in the semantic step, before generation. IDF, nesting more than
    one level deep, a discipline used twice in one top-level scenario and the
    variable types gantry can't generate yet are valid, recognized inputs that
    are not yet implemented.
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

    roots = root_scenario_names(parsed)

    # GEMSEO 7's bilevel formulations take scenarios one level deep: a scenario
    # nested in a sub-scenario crashes it while it builds the coupling structure.
    for root in roots:
        for ref in parsed.scenarios[root].disciplines:
            sub = resolve(parsed.scenarios, ref)
            if sub is not None and _scenario_has_sub(parsed, parsed.scenarios[sub]):
                raise NotImplementedError(
                    f"Scenario {sub!r} is nested in {root!r} and nests scenarios "
                    f"itself; only one level of nesting is supported"
                )

    # Within one top-level scenario, a discipline may be used only once: using
    # it in two of its scenarios (or twice in one) needs namespaces, which
    # gantry doesn't support yet. Separate top-level scenarios can share a
    # discipline, since each executor builds its own instances. Scenario
    # references (sub-scenarios) are excluded, however they are spelled.
    for root in roots:
        used_by: dict[str, list[str]] = {}
        display: dict[str, str] = {}
        for scenario_name in _tree_scenario_names(parsed, root):
            for disc in parsed.scenarios[scenario_name].disciplines:
                if resolve(parsed.scenarios, disc) is not None:
                    continue
                key = _normalize(disc)
                used_by.setdefault(key, []).append(scenario_name)
                display.setdefault(key, disc)
        for key, scenarios in used_by.items():
            if len(scenarios) > 1:
                raise NotImplementedError(
                    f"Discipline {display[key]!r} is used more than once in "
                    f"top-level scenario {root!r} (by scenarios "
                    f"{sorted(set(scenarios))}); a discipline may only be used "
                    f"once per top-level scenario"
                )


def _design_variables(parsed: TomlProblemDefinition):
    """Yield (index, Variable) for each variable used as a design variable."""
    design_var_names: set[str] = set()
    for scenario in parsed.scenarios.values():
        design_var_names.update(scenario.design_variables)

    # Unknown design variables are caught by check_variable_refs.
    for index, var in enumerate(parsed.variables):
        if var.name in design_var_names:
            yield index, var


def check_equal_bounds(parsed: TomlProblemDefinition) -> list[Diagnostic]:
    """Warn about variables pinned by equal lower and upper bounds.

    GEMSEO accepts it, but a component with equal bounds is a constant, so
    the bounds are likely a mistake whether or not the variable is a design
    variable today.
    """
    warnings = []
    for index, var in enumerate(parsed.variables):
        if var.lower_bound is None or var.upper_bound is None:
            continue
        lowers = _per_component(var.lower_bound, var.dimension)
        uppers = _per_component(var.upper_bound, var.dimension)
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


def _per_component(value: float | list[float], dimension: int) -> list[float]:
    """Broadcast a scalar bound to every component; pass a list through."""
    return value if isinstance(value, list) else [value] * dimension


def check_design_variable_has_default(
    parsed: TomlProblemDefinition,
) -> list[Diagnostic]:
    # A design variable needs a starting point (x0). GEMSEO has no current value
    # for it without a default, so a scenario cannot begin optimizing. Coupling
    # and other non-design variables may omit their default.
    """Check that every numeric design variable has a default value."""
    return [
        Diagnostic(
            DiagnosticCode.DESIGN_VARIABLE_WITHOUT_DEFAULT,
            f"Design variable {var.name!r}: default_value is required - it is the "
            f"optimization starting point (x0); GEMSEO has no current value for "
            f"the variable without it.",
            loc=toml_path("variables", index),
        )
        for index, var in _design_variables(parsed)
        # A categorical design variable is sampled by a DOE, which needs none.
        if var.default_value is None and var.data_type != DataType.CATEGORICAL
    ]


def check_variable_type_settings(parsed: TomlProblemDefinition) -> list[Diagnostic]:
    """Check that each variable's settings fit its data_type.

    A categorical variable takes a list of category labels and a label as its
    default, like GEMSEO's ``add_categorical_variable``. It has no bounds and a
    single component. The other types take numbers and no categories.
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
        if var.data_type != DataType.CATEGORICAL:
            if var.categories is not None:
                error(
                    index,
                    "categories",
                    f"{where}: categories only apply to data_type 'categorical', "
                    f"not {var.data_type.value!r}.",
                )
            if isinstance(var.default_value, str):
                error(
                    index,
                    "default_value",
                    f"{where}: default_value {var.default_value!r} is a string, "
                    f"which only a categorical variable takes.",
                )
            continue
        if not var.categories:
            error(
                index,
                "categories",
                f"{where}: a categorical variable needs a non-empty categories list.",
            )
        elif len(set(var.categories)) != len(var.categories):
            error(index, "categories", f"{where}: categories contain duplicates.")
        elif any(label.endswith("\0") for label in var.categories):
            # GEMSEO stores the labels in a NumPy string array, which drops
            # trailing NUL characters, so such a label would turn into another.
            error(
                index,
                "categories",
                f"{where}: a category ends with a NUL character, which GEMSEO drops.",
            )
        if var.dimension != 1:
            error(
                index,
                "dimension",
                f"{where}: a categorical variable has dimension 1, got {var.dimension}.",
            )
        for key, bound in (
            ("lower_bound", var.lower_bound),
            ("upper_bound", var.upper_bound),
        ):
            if bound is not None:
                error(index, key, f"{where}: a categorical variable takes no bounds.")
        if var.default_value is not None:
            if not isinstance(var.default_value, str):
                error(
                    index,
                    "default_value",
                    f"{where}: default_value must be one of the categories, "
                    f"got {var.default_value!r}.",
                )
            elif var.categories and var.default_value not in var.categories:
                error(
                    index,
                    "default_value",
                    f"{where}: default_value {var.default_value!r} is not one of "
                    f"the categories {var.categories}.",
                )
    return errors


def _categorical_names(parsed: TomlProblemDefinition) -> set[str]:
    """Return the names of the categorical variables."""
    return {v.name for v in parsed.variables if v.data_type == DataType.CATEGORICAL}


def check_categorical_scenario_roles(
    parsed: TomlProblemDefinition,
) -> list[Diagnostic]:
    """Check that no objective, constraint or observable is categorical.

    GEMSEO can't evaluate a categorical objective or constraint, and a
    categorical observable breaks exporting the results to a dataset.
    """
    categorical = _categorical_names(parsed)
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
    categorical_names = _categorical_names(parsed)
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


def _is_unbounded(var: TomlVariable) -> bool:
    """Return whether a component of a numeric variable lacks a finite bound."""
    for bound in (var.lower_bound, var.upper_bound):
        if bound is None:
            return True
        if not all(math.isfinite(b) for b in _per_component(bound, var.dimension)):
            return True
    return False


def check_categorical_scenario_bounds(
    parsed: TomlProblemDefinition,
) -> list[Diagnostic]:
    """Warn about unbounded design variables next to a categorical one.

    No GEMSEO optimizer handles a categorical design variable, so such a
    scenario is sampled by a design of experiments, and GEMSEO's DOEs refuse a
    design space with an unbounded component.
    """
    var_map = {v.name: v for v in parsed.variables}
    warnings = []
    for scenario_name, scenario in parsed.scenarios.items():
        variables = [var_map[n] for n in scenario.design_variables if n in var_map]
        if not any(v.data_type == DataType.CATEGORICAL for v in variables):
            continue
        unbounded = [
            v.name
            for v in variables
            if v.data_type != DataType.CATEGORICAL and _is_unbounded(v)
        ]
        if unbounded:
            warnings.append(
                Diagnostic(
                    DiagnosticCode.UNBOUNDED_DOE_VARIABLE,
                    f"Scenario {scenario_name!r}: design variables {unbounded} have "
                    f"no lower or upper bound, but the scenario has a categorical "
                    f"design variable, so it needs a DOE, and GEMSEO's DOEs need "
                    f"every component bounded.",
                    loc=toml_path("scenarios", scenario_name, "design_variables"),
                )
            )
    return warnings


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
    for name in sorted(_sub_scenario_names(parsed)):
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


def run_all(
    parsed: TomlProblemDefinition,
) -> tuple[list[Diagnostic], list[Diagnostic]]:
    """Run every semantic check.

    Args:
        parsed: The parsed TOML problem definition.

    Returns:
        The errors and the warnings.

    Raises:
        NotImplementedError: If the problem uses a feature gantry doesn't support yet.
    """
    # The other checks normalize names, which fails on names that can't become
    # identifiers, so report those alone.
    errors = check_generatable_names(parsed)
    if errors:
        return errors, []
    assert_supported(parsed)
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
    errors.extend(check_variable_type_settings(parsed))
    errors.extend(check_categorical_scenario_roles(parsed))
    errors.extend(check_categorical_single_objective(parsed))
    errors.extend(check_orphan_variables(parsed))
    errors.extend(check_discipline_inputs(parsed))
    errors.extend(check_design_variable_not_output(parsed))
    warnings.extend(check_discipline_outputs(parsed))
    warnings.extend(check_missing_units(parsed))
    warnings.extend(check_equal_bounds(parsed))
    warnings.extend(check_categorical_scenario_bounds(parsed))
    return errors, warnings


# TODO: consider warning/error for scenario with no design_variables - may be valid
# as pure MDA, investigate GEMSEO behaviour first

# TODO: consider coupling graph connectivity check - investigate GEMSEO's own
# handling, revisit alongside nested scenarios

# TODO: consider objective traceability check (design vars -> disciplines -> objective)
# - investigate GEMSEO behaviour first

# TODO: consider warning for variables missing default_value - investigate impact
# before adding
