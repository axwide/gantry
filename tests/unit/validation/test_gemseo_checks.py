import copy

import pytest

from gemseo_gantry.diagnostics import DiagnosticCode
from gemseo_gantry.parser.toml_data_model import TomlProblemDefinition
from gemseo_gantry.validation.gemseo_checks import run_all

# Sellar-like: two coupled disciplines and a system discipline.
_BASE = {
    "disciplines": {
        "d1": {"inputs": ["x", "z", "y2"], "outputs": ["y1"]},
        "d2": {"inputs": ["z", "y1"], "outputs": ["y2"]},
        "system": {"inputs": ["x", "z", "y1", "y2"], "outputs": ["obj", "c"]},
    },
    "variables": [
        {
            "name": "x",
            "data_type": "real",
            "dimension": 1,
            "lower_bound": 0.0,
            "upper_bound": 10.0,
            "default_value": 1.0,
        },
        {
            "name": "z",
            "data_type": "real",
            "dimension": 2,
            "lower_bound": [-10.0, 0.0],
            "upper_bound": 10.0,
            "default_value": [4.0, 3.0],
        },
        {"name": "y1", "data_type": "real", "dimension": 1},
        {"name": "y2", "data_type": "real", "dimension": 1},
        {"name": "obj", "data_type": "real", "dimension": 1},
        {"name": "c", "data_type": "real", "dimension": 1},
    ],
    "scenarios": {
        "sellar": {
            "design_variables": ["x", "z"],
            "disciplines": ["d1", "d2", "system"],
            "objectives": [{"variable": "obj"}],
            "constraints": [{"variable": "c"}],
        }
    },
}


_NOT_AN_OUTPUT = "No discipline known by formulation MDF has all outputs named ['x']."


def _make_discrete(raw, name, choices, **settings):
    """Replace a variable's declaration by a discrete one."""
    var = _var(raw, name)
    var.clear()
    var.update(name=name, data_type="discrete", choices=choices, **settings)


def _diagnostics(edit=None):
    raw = copy.deepcopy(_BASE)
    if edit is not None:
        edit(raw)
    return run_all(TomlProblemDefinition.model_validate(raw))


def _check(edit=None):
    errors, warnings = _diagnostics(edit)
    return [e.message for e in errors], [w.message for w in warnings]


def _var(raw, name):
    return next(v for v in raw["variables"] if v["name"] == name)


def _scenario(raw):
    return raw["scenarios"]["sellar"]


def test_valid_problem_passes():
    assert _check() == ([], [])


@pytest.mark.parametrize(
    ("edit", "expected"),
    [
        pytest.param(
            lambda raw: _var(raw, "x").update(lower_bound=5.0, upper_bound=1.0),
            "Variable 'x': The upper bounds must be greater than or equal to the lower bounds.",
            id="lower above upper",
        ),
        pytest.param(
            lambda raw: _var(raw, "x").update(default_value=20.0),
            "Variable 'x': The current value of variable 'x' (20.0) is not between",
            id="default out of bounds",
        ),
        pytest.param(
            lambda raw: _var(raw, "z").update(lower_bound=[0.0, 0.0, 0.0]),
            "Variable 'z': The lower bound should be of size 2.",
            id="bound of wrong length",
        ),
        pytest.param(
            lambda raw: _var(raw, "y1").update(
                lower_bound=0.0, upper_bound=1.0, default_value=5.0
            ),
            "Variable 'y1': The current value of variable 'y1' (5.0) is not between",
            id="non-design variable checked too",
        ),
        pytest.param(
            lambda raw: _var(raw, "y1").update(data_type="integer", default_value=2.5),
            "Variable 'y1': The following value of variable 'y1' is neither None nor "
            "integer",
            id="fractional integer default",
        ),
        pytest.param(
            lambda raw: _make_discrete(raw, "y1", [1.0, 2.0], default_value=1.5),
            "Variable 'y1': The following value of variable 'y1' is not among its "
            "choices",
            id="discrete default that isn't a choice",
        ),
        pytest.param(
            lambda raw: _make_discrete(raw, "x", [1.0, float("inf")]),
            "Variable 'x': The following choice is not a finite number",
            id="infinite choice",
        ),
    ],
)
def test_variable_errors_name_the_variable(edit, expected):
    errors, _ = _check(edit)
    assert len(errors) == 1
    assert errors[0].startswith(expected)


@pytest.mark.parametrize("default", [2.0, [2.0], None])
def test_discrete_design_variable_is_accepted(default):
    settings = {} if default is None else {"default_value": default}
    assert _check(lambda raw: _make_discrete(raw, "x", [4, 2, 2], **settings)) == (
        [],
        [],
    )


def test_one_element_default_is_broadcast():
    assert _check(lambda raw: _var(raw, "z").update(default_value=[4.0])) == ([], [])


def test_default_of_wrong_length_is_rejected():
    errors, _ = _check(lambda raw: _var(raw, "z").update(default_value=[4.0, 3.0, 2.0]))
    assert len(errors) == 1
    assert errors[0].startswith("Variable 'z': ")


def test_gemseo_accepts_equal_bounds():
    errors, _ = _check(
        lambda raw: _var(raw, "x").update(lower_bound=1.0, upper_bound=1.0)
    )
    assert errors == []


def test_rejected_design_variable_does_not_hide_scenario_errors():
    def edit(raw):
        _var(raw, "x").update(default_value=20.0)
        _scenario(raw)["constraints"].append({"variable": "x"})

    errors, _ = _check(edit)
    assert [e.split(":")[0] for e in errors] == [
        "Variable 'x'",
        "Scenario 'sellar', constraint 'x'",
    ]


def test_objective_that_is_not_an_output():
    errors, _ = _check(lambda raw: _scenario(raw)["objectives"][0].update(variable="x"))
    assert errors == [f"Scenario 'sellar', objective 'x': {_NOT_AN_OUTPUT}"]


def test_further_objective_that_is_not_an_output():
    errors, _ = _check(
        lambda raw: _scenario(raw)["objectives"].append({"variable": "x"})
    )
    assert errors == [f"Scenario 'sellar', objective 'x': {_NOT_AN_OUTPUT}"]


def test_several_objectives_pass():
    errors, _ = _check(
        lambda raw: _scenario(raw)["objectives"].append(
            {"variable": "c", "maximize": True}
        )
    )
    assert errors == []


def test_constraint_that_is_not_an_output():
    errors, _ = _check(
        lambda raw: _scenario(raw)["constraints"].append({"variable": "x"})
    )
    assert errors == [f"Scenario 'sellar', constraint 'x': {_NOT_AN_OUTPUT}"]


def test_observable_that_is_not_an_output():
    errors, _ = _check(lambda raw: _scenario(raw).update(observables=["x"]))
    assert errors == [f"Scenario 'sellar', observable 'x': {_NOT_AN_OUTPUT}"]


def test_duplicate_constraint():
    errors, _ = _check(
        lambda raw: _scenario(raw)["constraints"].append({"variable": "c"})
    )
    assert errors == [
        (
            "Scenario 'sellar', constraint 'c': The function name 'c' is already used "
            "by another function. Duplicated function names produce unpredictable "
            "behavior."
        )
    ]


def test_objective_reused_as_observable():
    errors, _ = _check(lambda raw: _scenario(raw).update(observables=["obj"]))
    assert len(errors) == 1
    assert errors[0].startswith("Scenario 'sellar', observable 'obj': ")


def test_design_variable_listed_twice():
    errors, _ = _check(lambda raw: _scenario(raw)["design_variables"].append("z"))
    assert errors == ["Scenario 'sellar': The variable 'z' already exists."]


def _nested(raw):
    raw["scenarios"] = {
        "sub": {
            "design_variables": ["x"],
            "disciplines": ["d1", "d2", "system"],
            "objectives": [{"variable": "obj"}],
        },
        "root": {
            "design_variables": ["z"],
            "disciplines": ["sub"],
            "objectives": [{"variable": "obj"}],
        },
    }


def test_nested_problem_passes():
    assert _check(_nested) == ([], [])


def test_failed_sub_scenario_is_reported_once():
    def edit(raw):
        _nested(raw)
        raw["scenarios"]["sub"]["objectives"][0]["variable"] = "x"

    errors, _ = _check(edit)
    assert len(errors) == 1
    assert errors[0].startswith("Scenario 'sub', objective 'x': ")


def _top_level_constraint(raw):
    # "c" is computed by "d3", a discipline of the root scenario, and by no
    # sub-scenario, so a bilevel formulation can't hand it down.
    _nested(raw)
    raw["disciplines"]["d3"] = {"inputs": ["z"], "outputs": ["c"]}
    raw["disciplines"]["system"]["outputs"] = ["obj"]
    raw["scenarios"]["root"]["disciplines"].append("d3")
    raw["scenarios"]["root"]["constraints"] = [{"variable": "c"}]


def test_constraint_only_the_top_level_computes_is_kept_there():
    assert _check(_top_level_constraint) == ([], [])


def test_constraint_a_sub_scenario_computes_is_accepted():
    def edit(raw):
        _nested(raw)
        raw["scenarios"]["root"]["constraints"] = [{"variable": "c"}]

    assert _check(edit) == ([], [])


def test_constraint_nothing_computes_is_an_error_under_bilevel():
    def edit(raw):
        _nested(raw)
        raw["scenarios"]["root"]["constraints"] = [{"variable": "z"}]

    errors, _ = _check(edit)
    assert len(errors) == 1
    assert errors[0].startswith("Scenario 'root', constraint 'z': ")


def test_design_variable_no_discipline_takes_is_dropped():
    def edit(raw):
        raw["disciplines"]["d1"]["inputs"] = ["z", "y2"]
        raw["disciplines"]["system"]["inputs"] = ["z", "y1", "y2"]

    errors, warnings = _diagnostics(edit)
    assert errors == []
    assert [(w.code, w.loc) for w in warnings] == [
        (DiagnosticCode.DROPPED_DESIGN_VARIABLE, "scenarios.sellar.design_variables[0]")
    ]


def test_scenario_left_without_design_variables_is_an_error():
    def edit(raw):
        raw["disciplines"]["d1"]["inputs"] = ["y2"]
        raw["disciplines"]["d2"]["inputs"] = ["y1"]
        raw["disciplines"]["system"]["inputs"] = ["y1", "y2"]

    errors, warnings = _diagnostics(edit)
    assert [(e.code, e.loc) for e in errors] == [
        (DiagnosticCode.EMPTY_DESIGN_SPACE, "scenarios.sellar.design_variables")
    ]
    assert [w.code for w in warnings] == [DiagnosticCode.DROPPED_DESIGN_VARIABLE] * 2


def test_root_design_variable_a_sub_scenario_optimizes_is_dropped():
    def edit(raw):
        _nested(raw)
        raw["scenarios"]["root"]["design_variables"] = ["x"]

    errors, warnings = _check(edit)
    assert errors == ["Scenario 'root': no design variable left, so it can't run"]
    assert warnings == [
        (
            "Scenario 'root': GEMSEO drops design variable 'x' "
            "(no discipline takes it, or a sub-scenario optimizes it)"
        )
    ]


def _suite(raw):
    # A second top-level scenario over the same disciplines, with x held fixed.
    raw["scenarios"]["z_only"] = {
        "design_variables": ["z"],
        "disciplines": ["d1", "d2", "system"],
        "objectives": [{"variable": "obj"}],
        "constraints": [{"variable": "c"}],
    }


def test_suite_sharing_disciplines_passes():
    assert _check(_suite) == ([], [])


def test_each_top_level_scenario_is_checked():
    def edit(raw):
        _suite(raw)
        raw["scenarios"]["z_only"]["objectives"][0]["variable"] = "x"

    errors, _ = _check(edit)
    assert len(errors) == 1
    assert errors[0].startswith("Scenario 'z_only', objective 'x': ")


def _shared_sub(raw):
    # Two bilevel top-level scenarios nest the same sub-scenario, and both hand
    # the constraint down to it.
    _nested(raw)
    raw["scenarios"]["root"]["constraints"] = [{"variable": "c"}]
    raw["scenarios"]["other"] = {
        "design_variables": ["z"],
        "disciplines": ["sub"],
        "objectives": [{"variable": "obj", "maximize": True}],
        "constraints": [{"variable": "c"}],
    }


def test_top_level_scenarios_can_share_a_sub_scenario():
    assert _check(_shared_sub) == ([], [])


def test_shared_sub_scenario_failure_is_reported_once():
    def edit(raw):
        _shared_sub(raw)
        raw["scenarios"]["sub"]["objectives"][0]["variable"] = "x"

    errors, _ = _check(edit)
    assert len(errors) == 1
    assert errors[0].startswith("Scenario 'sub', objective 'x': ")


@pytest.mark.parametrize(
    ("edit", "code", "loc"),
    [
        pytest.param(
            lambda raw: _var(raw, "y1").update(default_value=20.0, upper_bound=1.0),
            DiagnosticCode.REJECTED_VARIABLE,
            "variables[2]",
            id="variable",
        ),
        pytest.param(
            lambda raw: _scenario(raw)["objectives"].append({"variable": "x"}),
            DiagnosticCode.REJECTED_OBJECTIVE,
            "scenarios.sellar.objectives[1]",
            id="objective",
        ),
        pytest.param(
            lambda raw: _scenario(raw)["design_variables"].append("z"),
            DiagnosticCode.REJECTED_SCENARIO,
            "scenarios.sellar",
            id="scenario",
        ),
        pytest.param(
            lambda raw: _scenario(raw)["constraints"].append({"variable": "x"}),
            DiagnosticCode.REJECTED_CONSTRAINT,
            "scenarios.sellar.constraints[1]",
            id="constraint",
        ),
        pytest.param(
            lambda raw: _scenario(raw).update(observables=["y1", "x"]),
            DiagnosticCode.REJECTED_OBSERVABLE,
            "scenarios.sellar.observables[1]",
            id="observable",
        ),
    ],
)
def test_errors_carry_a_code_and_the_toml_entry(edit, code, loc):
    errors, _ = _diagnostics(edit)
    assert [(e.code, e.loc) for e in errors] == [(code, loc)]


def test_gemseo_log_level_is_restored():
    import logging

    logger = logging.getLogger("gemseo")
    before = logger.level
    _check()
    assert logger.level == before
