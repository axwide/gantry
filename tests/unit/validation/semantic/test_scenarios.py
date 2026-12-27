import pytest

from gemseo_gantry.diagnostics import Diagnostic, DiagnosticCode
from gemseo_gantry.parser.toml_data_model import (
    TomlObjective,
    TomlScenario,
)
from gemseo_gantry.validation import semantic
from gemseo_gantry.validation.semantic import (
    check_sampled_without_objective,
    check_sampling_only_scenarios,
    check_sub_scenario_single_objective,
    check_supported,
    run_all,
)
from tests.unit.validation.semantic._problems import (
    base_problem_dict,
    make_discipline,
    make_nested_problem,
    make_problem,
    make_variable,
    make_variable_with_default,
    parse_problem,
)


def test_root_scenario_may_have_several_objectives():
    assert check_sub_scenario_single_objective(make_nested_problem(["y"])) == []


def test_sub_scenario_with_several_objectives_is_invalid():
    violations = check_sub_scenario_single_objective(make_nested_problem(["y", "w"]))
    assert violations == [
        Diagnostic(
            DiagnosticCode.MULTI_OBJECTIVE_SUB_SCENARIO,
            "Scenario 'sub' is a sub-scenario with 2 objectives; only a root "
            "scenario can have more than one objective.",
            loc="scenarios.sub.objectives",
        )
    ]


def test_sub_scenario_with_vector_objective_is_invalid():
    violations = check_sub_scenario_single_objective(
        make_nested_problem(["y"], y_dimension=3)
    )
    assert violations == [
        Diagnostic(
            DiagnosticCode.MULTI_OBJECTIVE_SUB_SCENARIO,
            "Scenario 'sub' is a sub-scenario whose objective 'y' has dimension 3; "
            "only a root scenario can have a vector objective.",
            loc="scenarios.sub.objectives[0].variable",
        )
    ]


def test_root_scenario_may_have_vector_objective():
    parsed = make_problem(
        disciplines={"d": make_discipline(inputs=["x"], outputs=["y"])},
        variables=[
            make_variable_with_default("x", 1.0),
            make_variable("y", dimension=3),
        ],
        scenarios={
            "s": TomlScenario(
                design_variables=["x"],
                disciplines=["d"],
                objectives=[TomlObjective(variable="y")],
            )
        },
    )
    errors, _ = run_all(parsed)
    assert errors == []


def test_sub_scenario_objective_check_skips_unknown_variable():
    """Unknown objective variable is caught by check_variable_refs, not here."""
    assert check_sub_scenario_single_objective(make_nested_problem(["unknown"])) == []


def test_nesting_two_levels_deep_is_not_supported():

    def scenario(*disciplines):
        return TomlScenario(
            design_variables=[],
            disciplines=list(disciplines),
            objectives=[TomlObjective(variable="y")],
        )

    parsed = make_problem(
        disciplines={"d": make_discipline(inputs=["x"], outputs=["y"])},
        scenarios={
            "leaf": scenario("d"),
            "mid": scenario("leaf"),
            "root": scenario("mid"),
        },
    )
    [diagnostic] = check_supported(parsed)
    assert diagnostic.code == DiagnosticCode.UNSUPPORTED
    assert "one level of nesting" in diagnostic.message
    assert diagnostic.loc == "scenarios.root.disciplines[0]"


@pytest.mark.parametrize("data_type", ["catalog", "random"])
def test_variable_type_gantry_cannot_generate_is_not_supported(data_type):
    parsed = make_problem(variables=[make_variable("x", data_type=data_type)])
    [diagnostic] = check_supported(parsed)
    assert diagnostic.code == DiagnosticCode.UNSUPPORTED
    assert f"data_type '{data_type}'" in diagnostic.message
    assert diagnostic.loc == "variables[0].data_type"


@pytest.mark.parametrize("data_type", ["real", "integer", "discrete", "categorical"])
def test_variable_type_gantry_generates_is_supported(data_type):
    assert (
        check_supported(
            make_problem(variables=[make_variable("x", data_type=data_type)])
        )
        == []
    )


def test_nesting_without_bilevel_is_flagged():
    data = base_problem_dict()
    data["disciplines"]["disc_b"] = {"inputs": ["x"], "outputs": ["obj2"]}
    data["variables"].append({"name": "obj2", "data_type": "real", "dimension": 1})
    data["scenarios"]["sub"] = {
        "design_variables": ["x"],
        "disciplines": ["disc_a"],
        "objectives": [{"variable": "obj"}],
    }
    data["scenarios"]["main"] = {
        "design_variables": ["x"],
        "disciplines": ["disc_b", "Sub"],
        "formulation": "MDF",
        "objectives": [{"variable": "obj2"}],
    }
    violations = semantic.check_nesting_formulation(parse_problem(data))
    assert any("require 'BiLevel'" in v.message for v in violations)


def test_bilevel_without_subscenarios_is_flagged():
    data = base_problem_dict()
    data["scenarios"]["main"]["formulation"] = "BiLevel"
    violations = semantic.check_nesting_formulation(parse_problem(data))
    assert any("no sub-scenarios" in v.message for v in violations)


def test_nesting_with_default_bilevel_bcd_ok():
    data = base_problem_dict()
    data["disciplines"]["disc_b"] = {"inputs": ["x"], "outputs": ["obj2"]}
    data["variables"].append({"name": "obj2", "data_type": "real", "dimension": 1})
    data["scenarios"]["sub"] = {
        "design_variables": ["x"],
        "disciplines": ["disc_a"],
        "objectives": [{"variable": "obj"}],
    }
    data["scenarios"]["main"] = {
        "design_variables": ["x"],
        "disciplines": ["disc_b", "Sub"],
        "objectives": [{"variable": "obj2"}],
    }
    assert semantic.check_nesting_formulation(parse_problem(data)) == []


def test_idf_is_reported_unsupported():
    data = base_problem_dict()
    data["scenarios"]["main"]["formulation"] = "IDF"
    errors, warnings = semantic.run_all(parse_problem(data))
    [diagnostic] = errors
    assert diagnostic.code == DiagnosticCode.UNSUPPORTED
    assert "IDF" in diagnostic.message
    assert diagnostic.loc == "scenarios.main.formulation"
    assert warnings == []


def test_several_roots_are_valid():
    data = base_problem_dict()
    data["disciplines"]["disc_b"] = {"inputs": ["x"], "outputs": ["obj2"]}
    data["variables"].append({"name": "obj2", "data_type": "real", "dimension": 1})
    data["scenarios"]["second"] = {
        "design_variables": ["x"],
        "disciplines": ["disc_b"],
        "objectives": [{"variable": "obj2"}],
    }
    parsed = parse_problem(data)
    assert semantic.run_all(parsed)[0] == []
    assert semantic.root_scenario_names(parsed) == ["main", "second"]


def test_roots_share_a_discipline():
    data = base_problem_dict()
    data["scenarios"]["second"] = {
        "design_variables": ["x"],
        "disciplines": ["DiscA"],
        "objectives": [{"variable": "obj", "maximize": True}],
    }
    assert semantic.run_all(parse_problem(data))[0] == []


def test_roots_share_a_sub_scenario():
    data = base_problem_dict()
    data["disciplines"]["disc_b"] = {"inputs": ["x"], "outputs": ["obj2"]}
    data["disciplines"]["disc_c"] = {"inputs": ["x"], "outputs": ["obj3"]}
    data["variables"] += [
        {"name": "obj2", "data_type": "real", "dimension": 1},
        {"name": "obj3", "data_type": "real", "dimension": 1},
    ]
    data["scenarios"]["sub"] = {
        "design_variables": ["x"],
        "disciplines": ["disc_a"],
        "objectives": [{"variable": "obj"}],
    }
    for name, disc, obj in (("main", "disc_b", "obj2"), ("other", "disc_c", "obj3")):
        data["scenarios"][name] = {
            "design_variables": ["x"],
            "disciplines": [disc, "sub"],
            "objectives": [{"variable": obj}],
        }
    parsed = parse_problem(data)
    assert semantic.run_all(parsed)[0] == []
    assert semantic.root_scenario_names(parsed) == ["main", "other"]


def test_discipline_reused_across_scenarios_is_reported_unsupported():
    data = base_problem_dict()
    data["variables"].append({"name": "obj2", "data_type": "real", "dimension": 1})
    data["disciplines"]["disc_a"] = {"inputs": ["x"], "outputs": ["obj", "obj2"]}
    # disc_a is used by both the sub-scenario and the root.
    data["scenarios"]["sub"] = {
        "design_variables": ["x"],
        "disciplines": ["disc_a"],
        "objectives": [{"variable": "obj"}],
    }
    data["scenarios"]["main"] = {
        "design_variables": ["x"],
        "disciplines": ["disc_a", "Sub"],
        "objectives": [{"variable": "obj2"}],
    }
    errors, warnings = semantic.run_all(parse_problem(data))
    [diagnostic] = errors
    assert diagnostic.code == DiagnosticCode.UNSUPPORTED
    assert "already used by scenario" in diagnostic.message
    assert diagnostic.loc == "scenarios.sub.disciplines[0]"
    assert warnings == []


def test_discipline_listed_twice_in_one_scenario_is_reported_unsupported():
    data = base_problem_dict()
    data["scenarios"]["main"]["disciplines"] = ["disc_a", "disc_a"]
    errors, warnings = semantic.run_all(parse_problem(data))
    [diagnostic] = errors
    assert diagnostic.code == DiagnosticCode.UNSUPPORTED
    assert "already used by scenario" in diagnostic.message
    assert diagnostic.loc == "scenarios.main.disciplines[1]"
    assert warnings == []


def test_cycle_has_no_root():
    data = base_problem_dict()
    # two scenarios each nested under the other -> no root
    data["disciplines"]["disc_b"] = {"inputs": ["x"], "outputs": ["obj2"]}
    data["variables"].append({"name": "obj2", "data_type": "real", "dimension": 1})
    data["scenarios"]["main"] = {
        "design_variables": ["x"],
        "disciplines": ["disc_a", "Second"],
        "formulation": "BiLevel",
        "objectives": [{"variable": "obj"}],
    }
    data["scenarios"]["second"] = {
        "design_variables": ["x"],
        "disciplines": ["disc_b", "Main"],
        "formulation": "BiLevel",
        "objectives": [{"variable": "obj2"}],
    }
    (violation,) = semantic.check_root_exists(parse_problem(data))
    assert violation.code is DiagnosticCode.NO_ROOT_SCENARIO
    assert semantic.root_scenario_names(parse_problem(data)) == []


def test_reuse_inside_a_sub_scenario_shared_by_roots_is_reported_once():
    data = base_problem_dict()
    data["disciplines"]["disc_b"] = {"inputs": ["x"], "outputs": ["obj2"]}
    data["disciplines"]["disc_c"] = {"inputs": ["x"], "outputs": ["obj3"]}
    data["variables"] += [
        {"name": "obj2", "data_type": "real", "dimension": 1},
        {"name": "obj3", "data_type": "real", "dimension": 1},
    ]
    data["scenarios"]["sub"] = {
        "design_variables": ["x"],
        "disciplines": ["disc_a", "disc_a"],
        "objectives": [{"variable": "obj"}],
    }
    for name, disc, obj in (("main", "disc_b", "obj2"), ("other", "disc_c", "obj3")):
        data["scenarios"][name] = {
            "design_variables": ["x"],
            "disciplines": [disc, "sub"],
            "objectives": [{"variable": obj}],
        }
    errors, _ = semantic.run_all(parse_problem(data))
    [diagnostic] = errors
    assert diagnostic.code == DiagnosticCode.UNSUPPORTED
    assert diagnostic.loc == "scenarios.sub.disciplines[1]"


def _sampling_only(**settings):
    raw = base_problem_dict()
    del raw["scenarios"]["main"]["objectives"]
    raw["scenarios"]["main"] |= settings
    return parse_problem(raw)


def test_scenario_with_observables_needs_no_objective_but_warns():
    parsed = _sampling_only(observables=["obj"])
    assert check_sampling_only_scenarios(parsed) == []
    [warning] = check_sampled_without_objective(parsed)
    assert warning.code == DiagnosticCode.NO_OBJECTIVE
    assert warning.loc == "scenarios.main"
    assert "generates an EvaluationScenario" in warning.message


def test_scenario_with_an_objective_gets_no_sampling_warning():
    assert check_sampled_without_objective(parse_problem(base_problem_dict())) == []


def test_scenario_needs_an_objective_or_an_observable():
    [error] = check_sampling_only_scenarios(_sampling_only())
    assert error.code == DiagnosticCode.NO_OBJECTIVE_OR_OBSERVABLE
    assert error.loc == "scenarios.main"


@pytest.mark.parametrize("observables", [[], ["obj"]])
def test_constraints_need_an_objective(observables):
    parsed = _sampling_only(constraints=[{"variable": "obj"}], observables=observables)
    [error] = check_sampling_only_scenarios(parsed)
    assert error.code == DiagnosticCode.CONSTRAINT_WITHOUT_OBJECTIVE
    assert error.loc == "scenarios.main.constraints"


def test_sub_scenario_needs_an_objective():
    parsed = make_nested_problem([])
    [error] = check_sub_scenario_single_objective(parsed)
    assert error.code == DiagnosticCode.SUB_SCENARIO_WITHOUT_OBJECTIVE
    assert error.loc == "scenarios.sub"
    # Reported once, not also as a scenario with nothing to sample.
    assert check_sampling_only_scenarios(parsed) == []
