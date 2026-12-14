from gemseo_gantry.diagnostics import Diagnostic, DiagnosticCode
from gemseo_gantry.parser.toml_data_model import (
    TomlConstraint,
    TomlObjective,
    TomlScenario,
    TomlVariable,
)
from gemseo_gantry.validation.semantic import (
    check_design_variable_not_output,
    check_discipline_inputs,
    check_discipline_outputs,
    check_double_outputs,
    check_missing_units,
    check_orphan_variables,
    check_root_exists,
    check_scenario_disciplines,
    check_supported,
    check_variable_refs,
)
from tests.unit.validation.semantic._problems import (
    make_discipline,
    make_problem,
    make_scenario,
    make_variable,
)


def test_double_outputs_detected():
    parsed = make_problem(
        disciplines={
            "drag": make_discipline(inputs=["h"], outputs=["duty_cycle"]),
            "power": make_discipline(inputs=["h"], outputs=["duty_cycle"]),
        }
    )
    violations = check_double_outputs(parsed)
    assert len(violations) == 1
    assert "duty_cycle" in violations[0].message
    assert "drag" in violations[0].message
    assert "power" in violations[0].message


def test_double_outputs_none():
    parsed = make_problem(
        disciplines={
            "drag": make_discipline(inputs=["h"], outputs=["duty_cycle"]),
            "power": make_discipline(inputs=["duty_cycle"], outputs=["power_margin"]),
        }
    )
    assert check_double_outputs(parsed) == []


def test_variable_refs_unknown():
    parsed = make_problem(
        disciplines={"drag": make_discipline(inputs=["h"], outputs=["duty_cycle"])},
        variables=[make_variable("h")],  # duty_cycle missing
    )
    violations = check_variable_refs(parsed)
    assert any("duty_cycle" in v.message for v in violations)
    assert any("drag" in v.message for v in violations)


def test_variable_refs_suggests_close_match():
    parsed = make_problem(
        disciplines={
            "drag": make_discipline(inputs=["h"], outputs=["duty_cyclee"])
        },  # typo
        variables=[make_variable("h"), make_variable("duty_cycle")],
    )
    violations = check_variable_refs(parsed)
    assert any("duty_cyclee" in v.message for v in violations)
    assert any("duty_cycle" in v.message for v in violations)
    assert any("did you mean 'duty_cycle'?" in v.message for v in violations)


def test_variable_refs_ok():
    parsed = make_problem(
        disciplines={"drag": make_discipline(inputs=["h"], outputs=["duty_cycle"])},
        variables=[make_variable("h"), make_variable("duty_cycle")],
    )
    assert check_variable_refs(parsed) == []


def test_variable_refs_scenario_design_variable_unknown():
    parsed = make_problem(
        disciplines={"d": make_discipline(inputs=["x"], outputs=["y"])},
        variables=[make_variable("x"), make_variable("y")],
        scenarios={
            "s": TomlScenario(
                design_variables=["z"],  # unknown
                disciplines=["d"],
                objectives=[TomlObjective(variable="y")],
            )
        },
    )
    violations = check_variable_refs(parsed)
    assert any("z" in v.message for v in violations)


def test_variable_refs_scenario_objective_unknown():
    parsed = make_problem(
        disciplines={"d": make_discipline(inputs=["x"], outputs=["y"])},
        variables=[make_variable("x"), make_variable("y")],
        scenarios={
            "s": TomlScenario(
                design_variables=["x"],
                disciplines=["d"],
                objectives=[TomlObjective(variable="obj")],  # unknown
            )
        },
    )
    violations = check_variable_refs(parsed)
    assert any("obj" in v.message for v in violations)


def test_variable_refs_scenario_constraint_unknown():
    parsed = make_problem(
        disciplines={"d": make_discipline(inputs=["x"], outputs=["y"])},
        variables=[make_variable("x"), make_variable("y")],
        scenarios={
            "s": TomlScenario(
                design_variables=["x"],
                disciplines=["d"],
                objectives=[TomlObjective(variable="y")],
                constraints=[TomlConstraint(variable="c")],  # unknown
            )
        },
    )
    violations = check_variable_refs(parsed)
    assert any("c" in v.message for v in violations)


def test_variable_refs_scenario_observable_unknown():
    parsed = make_problem(
        disciplines={"d": make_discipline(inputs=["x"], outputs=["y"])},
        variables=[make_variable("x"), make_variable("y")],
        scenarios={
            "s": TomlScenario(
                design_variables=["x"],
                disciplines=["d"],
                objectives=[TomlObjective(variable="y")],
                observables=["obs"],  # unknown
            )
        },
    )
    violations = check_variable_refs(parsed)
    assert any("obs" in v.message for v in violations)


def test_variable_refs_scenario_all_known():
    parsed = make_problem(
        disciplines={"d": make_discipline(inputs=["x"], outputs=["y", "c", "obs"])},
        variables=[
            make_variable("x"),
            make_variable("y"),
            make_variable("c"),
            make_variable("obs"),
        ],
        scenarios={
            "s": TomlScenario(
                design_variables=["x"],
                disciplines=["d"],
                objectives=[TomlObjective(variable="y")],
                constraints=[TomlConstraint(variable="c")],
                observables=["obs"],
            )
        },
    )
    assert check_variable_refs(parsed) == []


def test_scenario_missing_discipline():
    parsed = make_problem(
        disciplines={"drag": make_discipline(outputs=["f"])},
        scenarios={"vleo": make_scenario(["drag", "ghost"], "f")},
    )
    violations = check_scenario_disciplines(parsed)
    assert any("ghost" in v.message for v in violations)
    assert any("vleo" in v.message for v in violations)


def test_scenario_reference_is_normalized_like_the_parser():
    # "aB" generates the class "AB", but the parser normalizes a reference "AB"
    # to "Ab", so accepting "AB" would leave a dangling reference.
    parsed = make_problem(
        disciplines={"aB": make_discipline(outputs=["y"])},
        scenarios={"s": make_scenario(["AB"])},
    )
    assert check_scenario_disciplines(parsed) == [
        Diagnostic(
            DiagnosticCode.UNKNOWN_DISCIPLINE,
            "Scenario 's' references unknown discipline 'AB'",
            loc="scenarios.s.disciplines[0]",
        )
    ]


def test_scenario_reference_by_class_name_is_accepted():
    parsed = make_problem(
        disciplines={"beam_mass": make_discipline(outputs=["y"])},
        scenarios={"s": make_scenario(["BeamMass"])},
    )
    assert check_scenario_disciplines(parsed) == []


def test_sub_scenario_reference_spelled_differently_still_nests():
    # The parser resolves "sub scenario" to the key "sub_scenario", so the nesting
    # checks must too, or "sub_scenario" would look like a second root.
    parsed = make_problem(
        disciplines={"d": make_discipline(inputs=["x"], outputs=["y"])},
        variables=[make_variable("x"), make_variable("y")],
        scenarios={
            "root": make_scenario(["sub scenario"]),
            "sub_scenario": make_scenario(["d"]),
        },
    )
    assert check_scenario_disciplines(parsed) == []
    assert check_supported(parsed) == []  # no "multiple root scenarios" error
    assert check_root_exists(parsed) == []


def test_scenario_disciplines_ok():
    parsed = make_problem(
        disciplines={
            "drag": make_discipline(outputs=["f"]),
            "power": make_discipline(inputs=["f"], outputs=["g"]),
        },
        scenarios={"vleo": make_scenario(["drag", "power"], "g")},
    )
    assert check_scenario_disciplines(parsed) == []


def test_every_objective_reference_is_checked():
    parsed = make_problem(
        disciplines={"d": make_discipline(inputs=["x"], outputs=["y"])},
        variables=[make_variable("x"), make_variable("y")],
        scenarios={
            "s": TomlScenario(
                design_variables=["x"],
                disciplines=["d"],
                objectives=[TomlObjective(variable="y"), TomlObjective(variable="yy")],
            )
        },
    )
    assert check_variable_refs(parsed) == [
        Diagnostic(
            DiagnosticCode.UNKNOWN_VARIABLE,
            "Scenario 's' references unknown variable 'yy' (did you mean 'y'?)",
            loc="scenarios.s.objectives[1].variable",
        )
    ]


def test_orphan_variable_detected():
    parsed = make_problem(
        disciplines={"d": make_discipline(inputs=["x"], outputs=["y"])},
        variables=[make_variable("x"), make_variable("y"), make_variable("orphan")],
    )
    violations = check_orphan_variables(parsed)
    assert any("orphan" in v.message for v in violations)


def test_no_orphan_when_used_as_design_var():
    parsed = make_problem(
        disciplines={"d": make_discipline(inputs=["x"], outputs=["y"])},
        variables=[make_variable("x"), make_variable("y"), make_variable("dv")],
        scenarios={
            "s": TomlScenario(
                design_variables=["dv"],
                disciplines=["d"],
                objectives=[TomlObjective(variable="y")],
            )
        },
    )
    assert check_orphan_variables(parsed) == []


def test_no_orphan_when_used_as_objective():
    parsed = make_problem(
        disciplines={"d": make_discipline(inputs=["x"], outputs=["y"])},
        variables=[make_variable("x"), make_variable("y")],
        scenarios={
            "s": TomlScenario(
                design_variables=["x"],
                disciplines=["d"],
                objectives=[TomlObjective(variable="y")],
            )
        },
    )
    assert check_orphan_variables(parsed) == []


def test_no_orphan_when_used_as_constraint():
    parsed = make_problem(
        disciplines={"d": make_discipline(inputs=["x"], outputs=["y", "c"])},
        variables=[make_variable("x"), make_variable("y"), make_variable("c")],
        scenarios={
            "s": TomlScenario(
                design_variables=["x"],
                disciplines=["d"],
                objectives=[TomlObjective(variable="y")],
                constraints=[TomlConstraint(variable="c")],  # c only referenced here
            )
        },
    )
    assert check_orphan_variables(parsed) == []


def test_no_orphan_when_used_as_observable():
    parsed = make_problem(
        disciplines={"d": make_discipline(inputs=["x"], outputs=["y", "obs"])},
        variables=[make_variable("x"), make_variable("y"), make_variable("obs")],
        scenarios={
            "s": TomlScenario(
                design_variables=["x"],
                disciplines=["d"],
                objectives=[TomlObjective(variable="y")],
                observables=["obs"],  # obs only referenced here
            )
        },
    )
    assert check_orphan_variables(parsed) == []


def test_no_orphans_when_all_referenced():
    parsed = make_problem(
        disciplines={"d": make_discipline(inputs=["x"], outputs=["y"])},
        variables=[make_variable("x"), make_variable("y")],
    )
    assert check_orphan_variables(parsed) == []


def test_discipline_no_inputs_is_error():
    parsed = make_problem(
        disciplines={"sink": make_discipline(inputs=[], outputs=["f"])}
    )
    violations = check_discipline_inputs(parsed)
    assert any("sink" in v.message for v in violations)
    assert any("input" in v.message.lower() for v in violations)


def test_discipline_with_inputs_ok():
    parsed = make_problem(
        disciplines={"d": make_discipline(inputs=["x"], outputs=["y"])}
    )
    assert check_discipline_inputs(parsed) == []


def test_discipline_no_outputs_is_warning():
    parsed = make_problem(
        disciplines={"source": make_discipline(inputs=["x"], outputs=[])}
    )
    warnings = check_discipline_outputs(parsed)
    assert any("source" in w.message for w in warnings)
    assert any("output" in w.message.lower() for w in warnings)


def test_discipline_with_outputs_no_warning():
    parsed = make_problem(
        disciplines={"d": make_discipline(inputs=["x"], outputs=["y"])}
    )
    assert check_discipline_outputs(parsed) == []


def test_design_var_is_discipline_output_error():
    parsed = make_problem(
        disciplines={
            "d": make_discipline(inputs=["u"], outputs=["x", "y"]),
        },
        variables=[make_variable("x"), make_variable("y"), make_variable("u")],
        scenarios={
            "s": TomlScenario(
                design_variables=["x"],  # x is also an output of d
                disciplines=["d"],
                objectives=[TomlObjective(variable="y")],
            )
        },
    )
    violations = check_design_variable_not_output(parsed)
    assert any("x" in v.message for v in violations)
    assert any("d" in v.message for v in violations)
    assert any("s" in v.message for v in violations)


def test_design_var_not_discipline_output_ok():
    parsed = make_problem(
        disciplines={"d": make_discipline(inputs=["x"], outputs=["y"])},
        variables=[make_variable("x"), make_variable("y")],
        scenarios={
            "s": TomlScenario(
                design_variables=["x"],
                disciplines=["d"],
                objectives=[TomlObjective(variable="y")],
            )
        },
    )
    assert check_design_variable_not_output(parsed) == []


def test_check_missing_units_no_warning_when_unit_set():
    parsed = make_problem(
        disciplines={"d": make_discipline(inputs=["x"], outputs=["y"])},
        variables=[make_variable("x", unit="m"), make_variable("y", unit="km")],
    )
    assert check_missing_units(parsed) == []


def test_check_missing_units_warns_when_unit_is_none():
    v = TomlVariable(name="x", data_type="real", dimension=1)  # unit=None
    parsed = make_problem(
        disciplines={"d": make_discipline(inputs=["x"])},
        variables=[v],
    )
    warnings = check_missing_units(parsed)
    assert len(warnings) == 1
    assert "x" in warnings[0].message
    assert "unit" in warnings[0].message


def test_check_missing_units_empty_string_suppresses_warning():
    v = TomlVariable(name="x", unit="", data_type="real", dimension=1)
    parsed = make_problem(
        disciplines={"d": make_discipline(inputs=["x"])},
        variables=[v],
    )
    assert check_missing_units(parsed) == []
