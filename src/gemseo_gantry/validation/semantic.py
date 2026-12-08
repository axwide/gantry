"""Semantic checks on a parsed problem definition.

Each ``check_*`` function takes the parsed TOML and returns one message per
violation, or an empty list when the check passes. ``run_all`` decides which
checks are errors and which are warnings.

These are the checks GEMSEO can't make: references between TOML entries, names
that would clash in generated code, and rules gantry adds on top of GEMSEO.
Whatever GEMSEO validates itself when the problem is built, such as bounds,
default values and whether an objective is an output, is left to
:mod:`.gemseo_checks`, which runs once these pass.
"""

from __future__ import annotations

import difflib
from collections.abc import Iterable

from slugify import slugify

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
from ..parser.toml_data_model import TomlProblemDefinition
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


def check_generatable_names(parsed: TomlProblemDefinition) -> list[str]:
    """Check that every name can become the identifiers gantry generates from it.

    A name with no letters or digits normalizes to nothing. A variable becomes a
    field of a pydantic grammar and of the generated IO classes, so it can't start
    with an underscore (as a leading digit makes it), use a name those classes
    already define, or reuse a ``BaseModel`` attribute or protected prefix.
    """
    violations = [
        f"{label} name {key!r} has no letters or digits, so it can't become a "
        "Python name"
        for label, keys in (
            ("Discipline", parsed.disciplines),
            ("Scenario", parsed.scenarios),
        )
        for key in keys
        if not pascalify(key)
    ]
    for variable in parsed.variables:
        slug = slugify(variable.name, separator="_")
        if not slug:
            violations.append(
                f"Variable name {variable.name!r} has no letters or digits, so it "
                "can't become a Python name"
            )
        elif slug[0].isdigit():
            violations.append(
                f"Variable {variable.name!r} starts with a digit, and its grammar "
                "field can't start with the underscore gantry would add; start "
                "the name with a letter"
            )
        elif slug in template_reserved_names():
            violations.append(
                f"Variable {variable.name!r} becomes {slug!r}, which the generated "
                "grammar or IO classes already use; rename the variable"
            )
        elif slug in pydantic_reserved_names() or slug.startswith(
            PYDANTIC_PROTECTED_PREFIXES
        ):
            violations.append(
                f"Variable {variable.name!r} becomes {slug!r}, which clashes with "
                "pydantic's BaseModel attributes in the generated grammar; "
                "rename the variable"
            )
    return violations


def check_duplicate_variable_names(parsed: TomlProblemDefinition) -> list[str]:
    """Check that no variable name is declared twice."""
    seen: set[str] = set()
    violations = []
    for var in parsed.variables:
        if var.name in seen:
            violations.append(
                f"Duplicate variable name {var.name!r} in [[variables]] - "
                f"each variable name must be unique."
            )
        seen.add(var.name)
    return violations


def check_double_outputs(parsed: TomlProblemDefinition) -> list[str]:
    """Check that no variable is output by more than one discipline."""
    output_by: dict[str, list[str]] = {}
    for disc_name, disc in parsed.disciplines.items():
        for var in disc.outputs:
            output_by.setdefault(var, []).append(disc_name)
    return [
        f"Variable {var!r} is output by multiple disciplines: {', '.join(producers)}"
        for var, producers in output_by.items()
        if len(producers) > 1
    ]


def check_variable_refs(parsed: TomlProblemDefinition) -> list[str]:
    """Check that disciplines and scenarios only reference declared variables."""
    known = {v.name for v in parsed.variables}
    violations = []

    def _check(name: str, context: str) -> None:
        if name not in known:
            suggestions = difflib.get_close_matches(name, known, n=1)
            msg = f"{context} references unknown variable {name!r}"
            if suggestions:
                msg += f" (did you mean {suggestions[0]!r}?)"
            violations.append(msg)

    for disc_name, disc in parsed.disciplines.items():
        for var in dict.fromkeys(disc.inputs + disc.outputs):
            _check(var, f"Discipline {disc_name!r}")

    for scenario_name, scenario in parsed.scenarios.items():
        ctx = f"Scenario {scenario_name!r}"
        for var in scenario.design_variables:
            _check(var, ctx)
        for objective in scenario.objectives:
            _check(objective.variable, ctx)
        for constraint in scenario.constraints:
            _check(constraint.variable, ctx)
        for var in scenario.observables:
            _check(var, ctx)

    return violations


def check_scenario_disciplines(parsed: TomlProblemDefinition) -> list[str]:
    # Build a set of known discipline/scenario names, including both raw and pascalified versions
    """Check that scenarios only list known disciplines or scenarios."""
    # Resolve references exactly as the parser does, so that a reference
    # accepted here always resolves when the problem is built.
    known = [*parsed.disciplines, *parsed.scenarios]
    return [
        f"Scenario {scenario_name!r} references unknown discipline {disc!r}"
        for scenario_name, scenario in parsed.scenarios.items()
        for disc in scenario.disciplines
        if resolve(known, disc) is None
    ]


def check_normalized_name_collisions(parsed: TomlProblemDefinition) -> list[str]:
    """Check that no two names become the same once turned into identifiers."""
    violations: list[str] = []

    def _check(names: list[str], normalize_fn, label: str) -> list[str]:
        seen: dict[str, str] = {}
        result = []
        for name in names:
            normalized = normalize_fn(name)
            # An exact repeat is reported by `check_duplicate_variable_names`.
            if seen.get(normalized) == name:
                continue
            if normalized in seen:
                result.append(
                    f"{label} names {seen[normalized]!r} and {name!r} "
                    f"both normalize to {normalized!r}"
                )
            else:
                seen[normalized] = name
        return result

    def _pascal(name: str) -> str:
        return _normalize(name)

    def _slug(name: str) -> str:
        return sanitize_identifier(slugify(name, separator="_"))

    violations.extend(_check(list(parsed.disciplines), _pascal, "Discipline"))
    violations.extend(_check(list(parsed.scenarios), _pascal, "Scenario"))
    violations.extend(_check([v.name for v in parsed.variables], _slug, "Variable"))
    return violations


def check_module_name_collisions(parsed: TomlProblemDefinition) -> list[str]:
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
    return [
        f"{' and '.join(sources)} both generate the module {module}.py; "
        "rename a discipline or scenario so that each file name is unique"
        for module, sources in origins.items()
        if len(set(sources)) > 1
    ]


def check_executor_name_collisions(parsed: TomlProblemDefinition) -> list[str]:
    """Check that every name in the generated executor means one thing.

    The executor names a scenario's variables after its module and imports each
    scenario's ``construct_<module>`` function. So a scenario ``ConstructRoot``
    next to a scenario ``Root`` would make ``construct_root`` a variable, and
    scenarios ``X`` and ``XFormulation`` would both use ``x_formulation``.
    """
    modules = {key: sanitize_identifier(snakify(key)) for key in parsed.scenarios}
    owners: dict[str, str] = {constructor_name(m): key for key, m in modules.items()}
    violations: list[str] = []
    for key, module in modules.items():
        for var in executor_variables(module):
            other = owners.setdefault(var, key)
            if other == key:
                continue
            violations.append(
                f"Scenarios {key!r} and {other!r} clash in the generated executor: "
                f"both need the name {var}; rename one of them"
            )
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


def check_nesting_formulation(parsed: TomlProblemDefinition) -> list[str]:
    """Validate that nesting and formulation type are consistent.

    A scenario containing sub-scenarios must use a bilevel formulation.
    A scenario using a bilevel formulation must contain at least one sub-scenario.
    """
    violations: list[str] = []
    for name, scenario in parsed.scenarios.items():
        has_sub = _scenario_has_sub(parsed, scenario)
        formulation = resolve_formulation(parsed, scenario)
        if has_sub and formulation not in BILEVEL_FORMULATIONS:
            violations.append(
                f"Scenario {name!r} contains sub-scenarios but uses formulation "
                f"{formulation.value!r}; nested scenarios require 'BiLevel' or "
                f"'BiLevelBCD'"
            )
        if not has_sub and formulation in BILEVEL_FORMULATIONS:
            violations.append(
                f"Scenario {name!r} uses bilevel formulation "
                f"{formulation.value!r} but has no sub-scenarios; "
                f"'BiLevel'/'BiLevelBCD' require at least one nested scenario"
            )
    return violations


def check_disjoint_discipline_scenario_names(
    parsed: TomlProblemDefinition,
) -> list[str]:
    """Discipline and scenario names must not collide after normalization.

    Nesting resolves a name in a scenario's ``disciplines`` against the union of
    discipline and scenario names, so a shared name would be ambiguous.
    """
    disc_by_norm = {_normalize(name): name for name in parsed.disciplines}
    violations: list[str] = []
    for scenario_name in parsed.scenarios:
        norm = _normalize(scenario_name)
        if norm in disc_by_norm:
            violations.append(
                f"Scenario {scenario_name!r} and discipline "
                f"{disc_by_norm[norm]!r} both normalize to {norm!r}; "
                f"discipline and scenario names must be distinct"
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


def check_root_exists(parsed: TomlProblemDefinition) -> list[str]:
    """Check that at least one root scenario exists.

    A root scenario is one that is not nested under any other scenario. If all
    scenarios are nested (e.g., due to a cycle), there is no root and the
    problem definition is invalid.
    """
    if not parsed.scenarios:
        return []
    subs = _sub_scenario_names(parsed)
    roots = [name for name in parsed.scenarios if name not in subs]
    if not roots:
        return [
            (
                "No root scenario found: every scenario is nested under another "
                "(a cycle); exactly one top-level scenario is required"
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

    subs = _sub_scenario_names(parsed)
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
            if sub is not None and _scenario_has_sub(parsed, parsed.scenarios[sub]):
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
            key = _normalize(disc)
            used_by.setdefault(key, []).append(scenario_name)
            display.setdefault(key, disc)
    for key, scenarios in used_by.items():
        if len(scenarios) > 1:
            raise NotImplementedError(
                f"Discipline {display[key]!r} is instantiated multiple times "
                f"(used by scenarios {sorted(set(scenarios))}); a discipline may "
                f"only be used once per problem"
            )


def _design_variables(parsed: TomlProblemDefinition):
    """Yield (name, Variable) for each variable used as a design variable."""
    design_var_names: set[str] = set()
    for scenario in parsed.scenarios.values():
        design_var_names.update(scenario.design_variables)

    var_map = {v.name: v for v in parsed.variables}
    for name in design_var_names:
        var = var_map.get(name)
        if var is None:
            continue  # caught by check_variable_refs
        yield name, var


def check_equal_bounds(parsed: TomlProblemDefinition) -> list[str]:
    """Warn about variables pinned by equal lower and upper bounds.

    GEMSEO accepts it, but a component with equal bounds is a constant, so
    the bounds are likely a mistake whether or not the variable is a design
    variable today.
    """
    warnings = []
    for var in parsed.variables:
        if var.lower_bound is None or var.upper_bound is None:
            continue
        lowers = _per_component(var.lower_bound, var.dimension)
        uppers = _per_component(var.upper_bound, var.dimension)
        if any(lower == upper for lower, upper in zip(lowers, uppers, strict=False)):
            warnings.append(
                f"Variable {var.name!r}: lower_bound equals upper_bound for at "
                f"least one component, which pins it to a constant."
            )
    return warnings


def _per_component(value: float | list[float], dimension: int) -> list[float]:
    """Broadcast a scalar bound to every component; pass a list through."""
    return value if isinstance(value, list) else [value] * dimension


def check_design_variable_has_default(parsed: TomlProblemDefinition) -> list[str]:
    # A design variable needs a starting point (x0). GEMSEO has no current value
    # for it without a default, so a scenario cannot begin optimizing. Coupling
    # and other non-design variables may omit their default.
    """Check that every numeric design variable has a default value."""
    violations = []
    for name, var in _design_variables(parsed):
        # A categorical design variable is sampled by a DOE, which needs none.
        if var.default_value is None and var.data_type != DataType.CATEGORICAL:
            violations.append(
                f"Design variable {name!r}: default_value is required - it is the "
                f"optimization starting point (x0); GEMSEO has no current value for "
                f"the variable without it."
            )
    return violations


def check_variable_type_settings(parsed: TomlProblemDefinition) -> list[str]:
    """Check that each variable's settings fit its data_type.

    A categorical variable takes a list of category labels and a label as its
    default, like GEMSEO's ``add_categorical_variable``. It has no bounds and a
    single component. The other types take numbers and no categories.
    """
    errors = []
    for var in parsed.variables:
        where = f"Variable {var.name!r}"
        if var.data_type != DataType.CATEGORICAL:
            if var.categories is not None:
                errors.append(
                    f"{where}: categories only apply to data_type 'categorical', "
                    f"not {var.data_type.value!r}."
                )
            if isinstance(var.default_value, str):
                errors.append(
                    f"{where}: default_value {var.default_value!r} is a string, "
                    f"which only a categorical variable takes."
                )
            continue
        if not var.categories:
            errors.append(
                f"{where}: a categorical variable needs a non-empty categories list."
            )
        elif len(set(var.categories)) != len(var.categories):
            errors.append(f"{where}: categories contain duplicates.")
        if var.dimension != 1:
            errors.append(
                f"{where}: a categorical variable has dimension 1, got {var.dimension}."
            )
        if var.lower_bound is not None or var.upper_bound is not None:
            errors.append(f"{where}: a categorical variable takes no bounds.")
        if var.default_value is not None:
            if not isinstance(var.default_value, str):
                errors.append(
                    f"{where}: default_value must be one of the categories, "
                    f"got {var.default_value!r}."
                )
            elif var.categories and var.default_value not in var.categories:
                errors.append(
                    f"{where}: default_value {var.default_value!r} is not one of "
                    f"the categories {var.categories}."
                )
    return errors


def check_categorical_scenario_roles(parsed: TomlProblemDefinition) -> list[str]:
    """Check that no objective, constraint or observable is categorical.

    GEMSEO can't evaluate a categorical objective or constraint, and a
    categorical observable breaks exporting the results to a dataset.
    """
    categorical = {
        v.name for v in parsed.variables if v.data_type == DataType.CATEGORICAL
    }
    errors = []
    for scenario_name, scenario in parsed.scenarios.items():
        roles = [("objective", o.variable) for o in scenario.objectives]
        roles += [("constraint", c.variable) for c in scenario.constraints]
        roles += [("observable", name) for name in scenario.observables]
        errors.extend(
            f"Scenario {scenario_name!r}: {role} {name!r} is categorical; "
            f"only design variables and couplings can be categorical."
            for role, name in roles
            if name in categorical
        )
    return errors


def check_categorical_single_objective(parsed: TomlProblemDefinition) -> list[str]:
    """Check that a scenario with a categorical design variable has one objective.

    GEMSEO can't compute the Pareto front of such a scenario, and
    ``OptimizationProblem.from_hdf`` computes it for a multi-objective problem,
    so the results could be written but never loaded back.
    """
    var_map = {v.name: v for v in parsed.variables}
    errors = []
    for scenario_name, scenario in parsed.scenarios.items():
        categorical = [
            name
            for name in scenario.design_variables
            if name in var_map and var_map[name].data_type == DataType.CATEGORICAL
        ]
        dimension = sum(
            var_map[o.variable].dimension
            for o in scenario.objectives
            if o.variable in var_map
        )
        if categorical and dimension > 1:
            errors.append(
                f"Scenario {scenario_name!r}: categorical design variables "
                f"{categorical} can't go with several objectives or a vector "
                f"objective; GEMSEO can't compute the Pareto front of such a "
                f"problem, so its results can't be loaded back."
            )
    return errors


def check_categorical_scenario_bounds(parsed: TomlProblemDefinition) -> list[str]:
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
            if v.data_type != DataType.CATEGORICAL
            and (v.lower_bound is None or v.upper_bound is None)
        ]
        if unbounded:
            warnings.append(
                f"Scenario {scenario_name!r}: design variables {unbounded} have no "
                f"lower or upper bound, but the scenario has a categorical design "
                f"variable, so it needs a DOE, and GEMSEO's DOEs need every "
                f"component bounded."
            )
    return warnings


def check_sub_scenario_single_objective(parsed: TomlProblemDefinition) -> list[str]:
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
                f"Scenario {name!r} is a sub-scenario with "
                f"{len(objectives)} objectives; only a root scenario can have "
                f"more than one objective."
            )
            continue
        var = var_map.get(objectives[0].variable)
        if var is not None and var.dimension > 1:
            violations.append(
                f"Scenario {name!r} is a sub-scenario whose objective "
                f"{var.name!r} has dimension {var.dimension}; only a root "
                f"scenario can have a vector objective."
            )
    return violations


def check_orphan_variables(parsed: TomlProblemDefinition) -> list[str]:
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
        f"Variable {var.name!r} is declared in [[variables]] but never referenced "
        f"by any discipline or scenario."
        for var in parsed.variables
        if var.name not in referenced
    ]


def check_discipline_inputs(parsed: TomlProblemDefinition) -> list[str]:
    """Check that every discipline has at least one input."""
    violations = []
    for disc_name, disc in parsed.disciplines.items():
        if not disc.inputs:
            violations.append(
                f"Discipline {disc_name!r} has no inputs - "
                f"a discipline must declare at least one input."
            )
    return violations


def check_discipline_outputs(parsed: TomlProblemDefinition) -> list[str]:
    """Warn about disciplines with no outputs."""
    warnings = []
    for disc_name, disc in parsed.disciplines.items():
        if not disc.outputs:
            warnings.append(
                f"Discipline {disc_name!r} has no outputs - it produces nothing "
                f"that other disciplines or the scenario can consume. This may be a mistake."
            )
    return warnings


def check_missing_units(parsed: TomlProblemDefinition) -> list[str]:
    """Warn about variables with no unit."""
    return [
        f"Variable {var.name!r} has no unit defined - units improve the "
        f"generated documentation. Set unit to an empty string to suppress "
        f"this warning."
        for var in parsed.variables
        if var.unit is None
    ]


def check_design_variable_not_output(parsed: TomlProblemDefinition) -> list[str]:
    """Check that no design variable is computed by a discipline of its scenario."""
    return [
        f"Scenario {scenario_name!r}: design variable {dv!r} is also "
        f"an output of discipline {disc_name!r} - a design variable "
        f"cannot be computed by a discipline."
        for scenario_name, scenario in parsed.scenarios.items()
        for ref in scenario.disciplines
        if (disc_name := resolve(parsed.disciplines, ref)) is not None
        for dv in scenario.design_variables
        if dv in parsed.disciplines[disc_name].outputs
    ]


def run_all(parsed: TomlProblemDefinition) -> tuple[list[str], list[str]]:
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
    warnings: list[str] = []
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
