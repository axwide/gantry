from gemseo_gantry.diagnostics import DiagnosticCode
from gemseo_gantry.parser.toml_data_model import (
    TomlObjective,
    TomlScenario,
    TomlVariable,
)
from gemseo_gantry.validation.semantic import (
    run_all,
)
from tests.unit.validation.semantic._problems import (
    make_discipline,
    make_nested_problem,
    make_problem,
    make_scenario,
    make_variable,
)


def test_run_all_discipline_no_outputs_is_warning_not_error():
    parsed = make_problem(
        disciplines={
            "d": make_discipline(inputs=["x"], outputs=["y"]),
            "sink": make_discipline(inputs=["y"], outputs=[]),
        },
        variables=[make_variable("x"), make_variable("y")],
    )
    errors, warnings = run_all(parsed)
    assert not any("sink" in e.message for e in errors)
    assert any("sink" in w.message for w in warnings)


def test_run_all_reports_ungeneratable_names_alone():
    # The other checks normalize names, which would fail on "-".
    parsed = make_problem(
        disciplines={"-": make_discipline()}, variables=[make_variable("x")]
    )
    errors, warnings = run_all(parsed)
    assert len(errors) == 1
    assert "Discipline name '-'" in errors[0].message
    assert warnings == []


def test_run_all_returns_errors_and_warnings():
    parsed = make_problem(
        disciplines={
            "drag": make_discipline(inputs=["h"], outputs=["duty_cycle"]),
            "power": make_discipline(
                inputs=["h"], outputs=["duty_cycle"]
            ),  # double output
        },
        scenarios={
            "vleo": make_scenario(["drag", "power", "ghost"], "duty_cycle")
        },  # ghost missing
    )
    errors, _ = run_all(parsed)
    assert any("duty_cycle" in v.message for v in errors)
    assert any("ghost" in v.message for v in errors)


def test_run_all_includes_sub_scenario_objective_violations():
    errors, _ = run_all(make_nested_problem(["y", "w"]))
    assert any("only a root scenario" in e.message for e in errors)


def test_run_all_missing_unit_goes_to_warnings_not_errors():
    v = TomlVariable(name="x", data_type="real", dimension=1)  # unit=None
    parsed = make_problem(
        disciplines={"d": make_discipline(inputs=["x"], outputs=["y"])},
        variables=[v, make_variable("y")],
    )
    errors, warnings = run_all(parsed)
    assert not any("unit" in e.message for e in errors)
    assert any("unit" in w.message for w in warnings)


def test_run_all_reports_equal_bounds_as_a_warning():
    parsed = make_problem(
        disciplines={"d": make_discipline(inputs=["x"], outputs=["y"])},
        variables=[
            make_variable("x", lower_bound=1.0, upper_bound=1.0),
            make_variable("y"),
        ],
    )
    errors, warnings = run_all(parsed)
    assert not any("equals upper_bound" in e.message for e in errors)
    assert any("equals upper_bound" in w.message for w in warnings)


def test_run_all_reports_a_reference_without_letters_alone():
    parsed = make_problem(
        disciplines={"d": make_discipline(inputs=["x"], outputs=["y"])},
        variables=[make_variable("x"), make_variable("y")],
        scenarios={
            "s": TomlScenario(
                design_variables=["x"],
                disciplines=["d", "--"],
                objectives=[TomlObjective(variable="y")],
            )
        },
    )
    errors, _ = run_all(parsed)
    assert [(e.code, e.loc) for e in errors] == [
        (DiagnosticCode.UNKNOWN_DISCIPLINE, "scenarios.s.disciplines[1]")
    ]
