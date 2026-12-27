import pytest

from gemseo_gantry.diagnostics import DiagnosticCode
from gemseo_gantry.parser.toml_data_model import (
    TomlConstraint,
    TomlObjective,
    TomlScenario,
    TomlVariable,
)
from gemseo_gantry.validation.semantic import (
    check_categorical_scenario_roles,
    check_categorical_single_objective,
    check_design_variable_has_default,
    check_equal_bounds,
    check_sampled_scenario_bounds,
    check_variable_type_settings,
)
from tests.unit.validation.semantic._problems import (
    make_discipline,
    make_problem,
    make_variable,
    make_variable_with_default,
)


def _categorical_scenario(*design_variables):
    return TomlScenario(
        design_variables=list(design_variables),
        disciplines=["d"],
        objectives=[TomlObjective(variable="y")],
    )


def _categorical(name="m", **settings):
    fields = {"categories": ["a", "b"], "default_value": "a"} | settings
    return TomlVariable(name=name, unit="", data_type="categorical", **fields)


def _design_scenario(design_vars: list[str], disc_name: str = "d") -> dict:
    return {
        "s": TomlScenario(
            design_variables=design_vars,
            disciplines=[disc_name],
            objectives=[TomlObjective(variable="y")],
        )
    }


def test_design_var_missing_default_is_error():
    # A design variable needs a starting point (x0); GEMSEO has no current value
    # without one, so optimization cannot begin.
    parsed = make_problem(
        disciplines={"d": make_discipline(inputs=["x"], outputs=["y"])},
        variables=[
            make_variable("x", lower_bound=0.0, upper_bound=10.0)
        ],  # no default_value
        scenarios=_design_scenario(["x"]),
    )
    violations = check_design_variable_has_default(parsed)
    assert any("x" in v.message for v in violations)
    assert any("default_value" in v.message for v in violations)


def test_design_var_with_default_is_ok():
    parsed = make_problem(
        disciplines={"d": make_discipline(inputs=["x"], outputs=["y"])},
        variables=[make_variable_with_default("x", default=5.0, lower=0.0, upper=10.0)],
        scenarios=_design_scenario(["x"]),
    )
    assert check_design_variable_has_default(parsed) == []


def test_non_design_var_missing_default_is_ok():
    # Coupling / non-design variables do not need a default.
    parsed = make_problem(
        disciplines={"d": make_discipline(inputs=["x"], outputs=["y"])},
        variables=[make_variable("x")],  # no default, not a design variable
        scenarios=_design_scenario([]),
    )
    assert check_design_variable_has_default(parsed) == []


def test_equal_bounds_warn():
    parsed = make_problem(
        variables=[make_variable("x", lower_bound=1.0, upper_bound=1.0)]
    )
    warnings = check_equal_bounds(parsed)
    assert len(warnings) == 1
    assert "'x'" in warnings[0].message
    assert "constant" in warnings[0].message


def test_one_pinned_component_warns():
    parsed = make_problem(
        variables=[
            make_variable(
                "z", dimension=2, lower_bound=[0.0, 1.0], upper_bound=[5.0, 1.0]
            )
        ]
    )
    assert len(check_equal_bounds(parsed)) == 1


def test_scalar_bound_against_list_bound():
    parsed = make_problem(
        variables=[
            make_variable("z", dimension=2, lower_bound=1.0, upper_bound=[1.0, 2.0])
        ]
    )
    assert len(check_equal_bounds(parsed)) == 1


def test_distinct_or_missing_bounds_are_fine():
    parsed = make_problem(
        variables=[
            make_variable("x", lower_bound=0.0, upper_bound=1.0),
            make_variable("w", lower_bound=1.0),
        ]
    )
    assert check_equal_bounds(parsed) == []


def test_valid_categorical_variable_passes():
    assert check_variable_type_settings(make_problem(variables=[_categorical()])) == []


@pytest.mark.parametrize(
    ("settings", "message"),
    [
        ({"categories": None}, "needs a non-empty categories list"),
        ({"categories": []}, "needs a non-empty categories list"),
        ({"categories": ["a", "a"]}, "duplicates"),
        ({"dimension": 2}, "has dimension 1"),
        ({"lower_bound": 0.0}, "takes no bounds"),
        ({"upper_bound": 1.0}, "takes no bounds"),
        ({"default_value": "c"}, "is not one of the categories"),
        ({"default_value": 1.0}, "must be one of the categories"),
    ],
)
def test_invalid_categorical_settings_rejected(settings, message):
    errors = check_variable_type_settings(
        make_problem(variables=[_categorical(**settings)])
    )
    assert len(errors) == 1
    assert message in errors[0].message


def _discrete(name="t", **settings):
    fields = {"choices": [1.0, 2.5], "default_value": 1.0} | settings
    return TomlVariable(name=name, unit="", data_type="discrete", **fields)


def test_valid_discrete_variable_passes():
    parsed = make_problem(variables=[_discrete()])
    assert check_variable_type_settings(parsed) == []
    assert check_equal_bounds(parsed) == []


@pytest.mark.parametrize(
    ("settings", "key", "message"),
    [
        ({"choices": None}, "choices", "needs a non-empty choices list"),
        ({"choices": []}, "choices", "needs a non-empty choices list"),
        ({"dimension": 2}, "dimension", "has dimension 1"),
        ({"lower_bound": 0.0}, "lower_bound", "takes no bounds"),
        ({"upper_bound": 1.0}, "upper_bound", "takes no bounds"),
        ({"default_value": "a"}, "default_value", "only a categorical variable takes"),
        ({"categories": ["a"]}, "categories", "only apply to data_type 'categorical'"),
    ],
)
def test_invalid_discrete_settings_rejected(settings, key, message):
    [error] = check_variable_type_settings(
        make_problem(variables=[_discrete(**settings)])
    )
    assert error.code == DiagnosticCode.INVALID_VARIABLE_SETTINGS
    assert error.loc == f"variables[0].{key}"
    assert message in error.message


@pytest.mark.parametrize("make", [make_variable, _categorical])
def test_choices_on_another_type_rejected(make):
    var = make("x").model_copy(update={"choices": [1.0]})
    [error] = check_variable_type_settings(make_problem(variables=[var]))
    assert "choices only apply to data_type 'discrete'" in error.message


@pytest.mark.parametrize("choices", [[2.0], [2.0, 2.0]])
def test_single_choice_warns_like_equal_bounds(choices):
    [warning] = check_equal_bounds(make_problem(variables=[_discrete(choices=choices)]))
    assert warning.code == DiagnosticCode.EQUAL_BOUNDS
    assert "constant" in warning.message


def test_categories_on_a_numeric_variable_rejected():
    var = TomlVariable(name="x", unit="m", categories=["a"])
    errors = check_variable_type_settings(make_problem(variables=[var]))
    assert [e.message for e in errors] == [
        "Variable 'x': categories only apply to data_type 'categorical', not 'real'."
    ]


def test_string_default_on_a_numeric_variable_rejected():
    var = TomlVariable(name="x", unit="m", default_value="a")
    errors = check_variable_type_settings(make_problem(variables=[var]))
    assert len(errors) == 1
    assert "only a categorical variable takes" in errors[0].message


@pytest.mark.parametrize("role", ["objective", "constraint", "observable"])
def test_categorical_objective_constraint_or_observable_rejected(role):
    scenario = TomlScenario(
        design_variables=["m"],
        disciplines=["d"],
        objectives=[TomlObjective(variable="m" if role == "objective" else "y")],
        constraints=[TomlConstraint(variable="m")] if role == "constraint" else [],
        observables=["m"] if role == "observable" else [],
    )
    errors = check_categorical_scenario_roles(
        make_problem(variables=[_categorical()], scenarios={"s": scenario})
    )
    message = (
        f"Scenario 's': {role} 'm' is categorical; only design variables and "
        "couplings can be categorical."
    )
    assert [e.message for e in errors] == [message]


def test_categorical_design_variable_and_coupling_pass():
    scenario = TomlScenario(
        design_variables=["m"],
        disciplines=["d"],
        objectives=[TomlObjective(variable="y")],
    )
    assert (
        check_categorical_scenario_roles(
            make_problem(variables=[_categorical()], scenarios={"s": scenario})
        )
        == []
    )


def test_categorical_design_variable_needs_no_default():
    parsed = make_problem(
        variables=[_categorical(default_value=None)],
        scenarios={"s": _categorical_scenario("m")},
    )
    assert check_design_variable_has_default(parsed) == []


def test_unbounded_design_variable_next_to_a_categorical_one_warns():
    parsed = make_problem(
        variables=[
            _categorical(),
            make_variable("x"),
            make_variable("b", lower_bound=0, upper_bound=1),
        ],
        scenarios={"s": _categorical_scenario("m", "x", "b")},
    )
    warnings = check_sampled_scenario_bounds(parsed)
    assert len(warnings) == 1
    assert warnings[0].message == (
        "Scenario 's': design variables ['x'] lack a lower or an upper bound. gantry "
        "scaffolds this scenario with LHS, because of its categorical, discrete or "
        "integer design variables ['m'], and LHS can't sample an unbounded variable. "
        "Add the bounds, or replace LHS in the executor with CustomDOE and your own "
        "samples."
    )


@pytest.mark.parametrize(
    ("sampled", "unbounded"),
    [
        (_discrete("t"), "['x']"),
        (
            make_variable("t", data_type="integer", lower_bound=0, upper_bound=1),
            "['x']",
        ),
        (make_variable("t", data_type="integer"), "['t', 'x']"),
    ],
)
def test_unbounded_design_variable_in_a_sampled_scenario_warns(sampled, unbounded):
    parsed = make_problem(
        variables=[sampled, make_variable("x")],
        scenarios={"s": _categorical_scenario("t", "x")},
    )
    [warning] = check_sampled_scenario_bounds(parsed)
    assert warning.code == DiagnosticCode.UNBOUNDED_DOE_VARIABLE
    assert f"design variables {unbounded} lack" in warning.message


def test_discrete_design_variable_next_to_a_categorical_one_needs_no_bounds():
    parsed = make_problem(
        variables=[_categorical(), _discrete()],
        scenarios={"s": _categorical_scenario("m", "t")},
    )
    assert check_sampled_scenario_bounds(parsed) == []


def test_unbounded_design_variable_in_an_optimized_scenario_passes():
    parsed = make_problem(
        variables=[make_variable("x")], scenarios={"s": _categorical_scenario("x")}
    )
    assert check_sampled_scenario_bounds(parsed) == []


@pytest.mark.parametrize(
    ("objectives", "dimension", "rejected"),
    [(["y"], 1, False), (["y", "z"], 1, True), (["y"], 2, True)],
)
def test_categorical_design_variable_needs_a_single_scalar_objective(
    objectives, dimension, rejected
):
    scenario = TomlScenario(
        design_variables=["m"],
        disciplines=["d"],
        objectives=[TomlObjective(variable=name) for name in objectives],
    )
    parsed = make_problem(
        variables=[
            _categorical(),
            make_variable("y", dimension=dimension),
            make_variable("z"),
        ],
        scenarios={"s": scenario},
    )
    errors = check_categorical_single_objective(parsed)
    assert bool(errors) is rejected


def test_categorical_checks_report_their_codes_and_locations():
    scenario = TomlScenario(
        design_variables=["m", "x"],
        disciplines=["d"],
        objectives=[TomlObjective(variable="y"), TomlObjective(variable="m")],
    )
    parsed = make_problem(
        variables=[
            _categorical(lower_bound=0.0),
            make_variable("x"),
            make_variable("y"),
        ],
        scenarios={"s": scenario},
    )
    found = [
        (d.code, d.loc)
        for check in (
            check_variable_type_settings,
            check_categorical_scenario_roles,
            check_categorical_single_objective,
            check_sampled_scenario_bounds,
        )
        for d in check(parsed)
    ]
    assert found == [
        (DiagnosticCode.INVALID_VARIABLE_SETTINGS, "variables[0].lower_bound"),
        (DiagnosticCode.CATEGORICAL_NOT_ALLOWED, "scenarios.s.objectives[1].variable"),
        (DiagnosticCode.CATEGORICAL_MULTI_OBJECTIVE, "scenarios.s.objectives"),
        (DiagnosticCode.UNBOUNDED_DOE_VARIABLE, "scenarios.s.design_variables"),
    ]


def test_category_ending_with_nul_rejected():
    errors = check_variable_type_settings(
        make_problem(variables=[_categorical(categories=["a", "a\0"])])
    )
    assert len(errors) == 1
    assert "NUL" in errors[0].message


@pytest.mark.parametrize(
    ("lower", "upper", "warns"),
    [
        (0.0, 1.0, False),
        (float("-inf"), 1.0, True),
        (0.0, float("inf"), True),
        ([0.0, float("-inf")], 1.0, True),
    ],
)
def test_infinite_bound_next_to_a_categorical_design_variable_warns(
    lower, upper, warns
):
    parsed = make_problem(
        variables=[
            _categorical(),
            make_variable("x", dimension=2, lower_bound=lower, upper_bound=upper),
        ],
        scenarios={"s": _categorical_scenario("m", "x")},
    )
    assert bool(check_sampled_scenario_bounds(parsed)) is warns


def _sampled_scenario(*design_variables):
    return TomlScenario(
        design_variables=list(design_variables), disciplines=["d"], observables=["y"]
    )


def test_unbounded_design_variable_without_an_objective_warns():
    parsed = make_problem(
        variables=[make_variable("x")], scenarios={"s": _sampled_scenario("x")}
    )
    [warning] = check_sampled_scenario_bounds(parsed)
    assert warning.code == DiagnosticCode.UNBOUNDED_DOE_VARIABLE
    assert "with LHS, because it has no objective, and" in warning.message


def test_design_variable_that_is_only_sampled_needs_no_default():
    parsed = make_problem(
        variables=[make_variable("x")], scenarios={"s": _sampled_scenario("x")}
    )
    assert check_design_variable_has_default(parsed) == []


def test_design_variable_optimized_by_another_scenario_needs_a_default():
    parsed = make_problem(
        variables=[make_variable("x")],
        scenarios=_design_scenario(["x"]) | {"sweep": _sampled_scenario("x")},
    )
    assert len(check_design_variable_has_default(parsed)) == 1
