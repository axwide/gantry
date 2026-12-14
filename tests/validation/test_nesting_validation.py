from gemseo_gantry.diagnostics import DiagnosticCode
from gemseo_gantry.parser.toml_data_model import TomlProblemDefinition
from gemseo_gantry.validation import semantic


def _parsed(toml_dict):
    return TomlProblemDefinition.model_validate(toml_dict)


def _base():
    return {
        "disciplines": {"disc_a": {"inputs": ["x"], "outputs": ["obj"]}},
        "variables": [
            {
                "name": "x",
                "data_type": "real",
                "dimension": 1,
                "lower_bound": 0.0,
                "upper_bound": 1.0,
                "default_value": 0.5,
            },
            {"name": "obj", "data_type": "real", "dimension": 1},
        ],
        "scenarios": {
            "main": {
                "design_variables": ["x"],
                "disciplines": ["disc_a"],
                "objectives": [{"variable": "obj"}],
            }
        },
    }


def test_disjoint_names_flags_clash():
    data = _base()
    # a discipline and a scenario both normalize to "DiscA"
    data["disciplines"]["disc_a"] = {"inputs": ["x"], "outputs": ["obj"]}
    data["scenarios"]["disc_a"] = {
        "design_variables": ["x"],
        "disciplines": ["disc_a"],
        "objectives": [{"variable": "obj"}],
    }
    violations = semantic.check_disjoint_discipline_scenario_names(_parsed(data))
    assert any("DiscA" in v.message for v in violations)


def test_disjoint_names_ok_when_distinct():
    violations = semantic.check_disjoint_discipline_scenario_names(_parsed(_base()))
    assert violations == []


def test_nesting_without_bilevel_is_flagged():
    data = _base()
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
    violations = semantic.check_nesting_formulation(_parsed(data))
    assert any("require 'BiLevel'" in v.message for v in violations)


def test_bilevel_without_subscenarios_is_flagged():
    data = _base()
    data["scenarios"]["main"]["formulation"] = "BiLevel"
    violations = semantic.check_nesting_formulation(_parsed(data))
    assert any("no sub-scenarios" in v.message for v in violations)


def test_nesting_with_default_bilevel_bcd_ok():
    data = _base()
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
    assert semantic.check_nesting_formulation(_parsed(data)) == []


def test_idf_is_reported_unsupported():
    data = _base()
    data["scenarios"]["main"]["formulation"] = "IDF"
    errors, warnings = semantic.run_all(_parsed(data))
    [diagnostic] = errors
    assert diagnostic.code == DiagnosticCode.UNSUPPORTED
    assert "IDF" in diagnostic.message
    assert diagnostic.loc == "scenarios.main.formulation"
    assert warnings == []


def test_several_roots_are_valid():
    data = _base()
    data["disciplines"]["disc_b"] = {"inputs": ["x"], "outputs": ["obj2"]}
    data["variables"].append({"name": "obj2", "data_type": "real", "dimension": 1})
    data["scenarios"]["second"] = {
        "design_variables": ["x"],
        "disciplines": ["disc_b"],
        "objectives": [{"variable": "obj2"}],
    }
    parsed = _parsed(data)
    assert semantic.run_all(parsed)[0] == []
    assert semantic.root_scenario_names(parsed) == ["main", "second"]


def test_roots_share_a_discipline():
    data = _base()
    data["scenarios"]["second"] = {
        "design_variables": ["x"],
        "disciplines": ["DiscA"],
        "objectives": [{"variable": "obj", "maximize": True}],
    }
    assert semantic.run_all(_parsed(data))[0] == []


def test_roots_share_a_sub_scenario():
    data = _base()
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
    parsed = _parsed(data)
    assert semantic.run_all(parsed)[0] == []
    assert semantic.root_scenario_names(parsed) == ["main", "other"]


def test_discipline_reused_across_scenarios_is_reported_unsupported():
    data = _base()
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
    errors, warnings = semantic.run_all(_parsed(data))
    [diagnostic] = errors
    assert diagnostic.code == DiagnosticCode.UNSUPPORTED
    assert "already used by scenario" in diagnostic.message
    assert diagnostic.loc == "scenarios.sub.disciplines[0]"
    assert warnings == []


def test_discipline_listed_twice_in_one_scenario_is_reported_unsupported():
    data = _base()
    data["scenarios"]["main"]["disciplines"] = ["disc_a", "disc_a"]
    errors, warnings = semantic.run_all(_parsed(data))
    [diagnostic] = errors
    assert diagnostic.code == DiagnosticCode.UNSUPPORTED
    assert "already used by scenario" in diagnostic.message
    assert diagnostic.loc == "scenarios.main.disciplines[1]"
    assert warnings == []


def test_cycle_has_no_root():
    data = _base()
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
    (violation,) = semantic.check_root_exists(_parsed(data))
    assert violation.code is DiagnosticCode.NO_ROOT_SCENARIO
    assert semantic.root_scenario_names(_parsed(data)) == []


def test_reuse_inside_a_sub_scenario_shared_by_roots_is_reported_once():
    data = _base()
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
    errors, _ = semantic.run_all(_parsed(data))
    [diagnostic] = errors
    assert diagnostic.code == DiagnosticCode.UNSUPPORTED
    assert diagnostic.loc == "scenarios.sub.disciplines[1]"
