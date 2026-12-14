import pytest
from pydantic import ValidationError

from gemseo_gantry.diagnostics import Diagnostic, DiagnosticCode
from gemseo_gantry.parser.toml_data_model import (
    TomlConstraint,
    TomlDiscipline,
    TomlObjective,
    TomlProblemDefinition,
    TomlScenario,
    TomlVariable,
)
from gemseo_gantry.validation.semantic import (
    check_categorical_scenario_bounds,
    check_categorical_scenario_roles,
    check_categorical_single_objective,
    check_design_variable_has_default,
    check_design_variable_not_output,
    check_discipline_inputs,
    check_discipline_outputs,
    check_double_outputs,
    check_duplicate_variable_names,
    check_equal_bounds,
    check_executor_name_collisions,
    check_generatable_names,
    check_missing_units,
    check_module_name_collisions,
    check_normalized_name_collisions,
    check_orphan_variables,
    check_root_exists,
    check_scenario_disciplines,
    check_sub_scenario_single_objective,
    check_supported,
    check_variable_refs,
    check_variable_type_settings,
    run_all,
)

# -- helpers -------------------------------------------------------------------


def _make(disciplines=None, variables=None, scenarios=None):
    # model_construct bypasses validators - lets us build invalid states for testing
    return TomlProblemDefinition.model_construct(
        disciplines=disciplines or {},
        variables=variables or [],
        scenarios=scenarios or {},
    )


def _disc(inputs=(), outputs=()):
    return TomlDiscipline(inputs=list(inputs), outputs=list(outputs))


def _var(
    name, unit="m", data_type="real", dimension=1, lower_bound=None, upper_bound=None
):
    return TomlVariable(
        name=name,
        unit=unit,
        data_type=data_type,
        dimension=dimension,
        lower_bound=lower_bound,
        upper_bound=upper_bound,
    )


def _var_with_default(name, default, lower=None, upper=None):
    return TomlVariable(
        name=name,
        unit="m",
        data_type="real",
        dimension=1,
        default_value=default,
        lower_bound=lower,
        upper_bound=upper,
    )


def _scenario(disciplines, objective_var="y"):
    return TomlScenario(
        design_variables=[],
        disciplines=list(disciplines),
        objectives=[TomlObjective(variable=objective_var)],
    )


# -- check_duplicate_variable_names --------------------------------------------


def test_duplicate_variable_name_detected():
    parsed = _make(
        disciplines={"d": _disc(inputs=["x"], outputs=["y"])},
        variables=[_var("x"), _var("x")],  # duplicate
    )
    violations = check_duplicate_variable_names(parsed)
    assert any("x" in v.message for v in violations)
    assert any(
        "duplicate" in v.message.lower() or "unique" in v.message.lower()
        for v in violations
    )


def test_no_duplicate_variable_names_ok():
    parsed = _make(
        disciplines={"d": _disc(inputs=["x"], outputs=["y"])},
        variables=[_var("x"), _var("y")],
    )
    assert check_duplicate_variable_names(parsed) == []


# -- check_double_outputs ------------------------------------------------------


def test_double_outputs_detected():
    parsed = _make(
        disciplines={
            "drag": _disc(inputs=["h"], outputs=["duty_cycle"]),
            "power": _disc(inputs=["h"], outputs=["duty_cycle"]),
        }
    )
    violations = check_double_outputs(parsed)
    assert len(violations) == 1
    assert "duty_cycle" in violations[0].message
    assert "drag" in violations[0].message
    assert "power" in violations[0].message


def test_double_outputs_none():
    parsed = _make(
        disciplines={
            "drag": _disc(inputs=["h"], outputs=["duty_cycle"]),
            "power": _disc(inputs=["duty_cycle"], outputs=["power_margin"]),
        }
    )
    assert check_double_outputs(parsed) == []


# -- check_variable_refs -------------------------------------------------------


def test_variable_refs_unknown():
    parsed = _make(
        disciplines={"drag": _disc(inputs=["h"], outputs=["duty_cycle"])},
        variables=[_var("h")],  # duty_cycle missing
    )
    violations = check_variable_refs(parsed)
    assert any("duty_cycle" in v.message for v in violations)
    assert any("drag" in v.message for v in violations)


def test_variable_refs_suggests_close_match():
    parsed = _make(
        disciplines={"drag": _disc(inputs=["h"], outputs=["duty_cyclee"])},  # typo
        variables=[_var("h"), _var("duty_cycle")],
    )
    violations = check_variable_refs(parsed)
    assert any("duty_cyclee" in v.message for v in violations)
    assert any("duty_cycle" in v.message for v in violations)
    assert any("did you mean 'duty_cycle'?" in v.message for v in violations)


def test_variable_refs_ok():
    parsed = _make(
        disciplines={"drag": _disc(inputs=["h"], outputs=["duty_cycle"])},
        variables=[_var("h"), _var("duty_cycle")],
    )
    assert check_variable_refs(parsed) == []


def test_variable_refs_scenario_design_variable_unknown():
    parsed = _make(
        disciplines={"d": _disc(inputs=["x"], outputs=["y"])},
        variables=[_var("x"), _var("y")],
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
    parsed = _make(
        disciplines={"d": _disc(inputs=["x"], outputs=["y"])},
        variables=[_var("x"), _var("y")],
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
    parsed = _make(
        disciplines={"d": _disc(inputs=["x"], outputs=["y"])},
        variables=[_var("x"), _var("y")],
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
    parsed = _make(
        disciplines={"d": _disc(inputs=["x"], outputs=["y"])},
        variables=[_var("x"), _var("y")],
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
    parsed = _make(
        disciplines={"d": _disc(inputs=["x"], outputs=["y", "c", "obs"])},
        variables=[_var("x"), _var("y"), _var("c"), _var("obs")],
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


# -- check_scenario_disciplines ------------------------------------------------


def test_scenario_missing_discipline():
    parsed = _make(
        disciplines={"drag": _disc(outputs=["f"])},
        scenarios={"vleo": _scenario(["drag", "ghost"], "f")},
    )
    violations = check_scenario_disciplines(parsed)
    assert any("ghost" in v.message for v in violations)
    assert any("vleo" in v.message for v in violations)


def test_scenario_reference_is_normalized_like_the_parser():
    # "aB" generates the class "AB", but the parser normalizes a reference "AB"
    # to "Ab", so accepting "AB" would leave a dangling reference.
    parsed = _make(
        disciplines={"aB": _disc(outputs=["y"])},
        scenarios={"s": _scenario(["AB"])},
    )
    assert check_scenario_disciplines(parsed) == [
        Diagnostic(
            DiagnosticCode.UNKNOWN_DISCIPLINE,
            "Scenario 's' references unknown discipline 'AB'",
            loc="scenarios.s.disciplines[0]",
        )
    ]


def test_scenario_reference_by_class_name_is_accepted():
    parsed = _make(
        disciplines={"beam_mass": _disc(outputs=["y"])},
        scenarios={"s": _scenario(["BeamMass"])},
    )
    assert check_scenario_disciplines(parsed) == []


def test_sub_scenario_reference_spelled_differently_still_nests():
    # The parser resolves "sub scenario" to the key "sub_scenario", so the nesting
    # checks must too, or "sub_scenario" would look like a second root.
    parsed = _make(
        disciplines={"d": _disc(inputs=["x"], outputs=["y"])},
        variables=[_var("x"), _var("y")],
        scenarios={
            "root": _scenario(["sub scenario"]),
            "sub_scenario": _scenario(["d"]),
        },
    )
    assert check_scenario_disciplines(parsed) == []
    assert check_supported(parsed) == []  # no "multiple root scenarios" error
    assert check_root_exists(parsed) == []


def test_scenario_disciplines_ok():
    parsed = _make(
        disciplines={
            "drag": _disc(outputs=["f"]),
            "power": _disc(inputs=["f"], outputs=["g"]),
        },
        scenarios={"vleo": _scenario(["drag", "power"], "g")},
    )
    assert check_scenario_disciplines(parsed) == []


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
    parsed = _make(
        disciplines={"d": _disc(inputs=["x"], outputs=["y"])},
        variables=[_var("x", lower_bound=0.0, upper_bound=10.0)],  # no default_value
        scenarios=_design_scenario(["x"]),
    )
    violations = check_design_variable_has_default(parsed)
    assert any("x" in v.message for v in violations)
    assert any("default_value" in v.message for v in violations)


def test_design_var_with_default_is_ok():
    parsed = _make(
        disciplines={"d": _disc(inputs=["x"], outputs=["y"])},
        variables=[_var_with_default("x", default=5.0, lower=0.0, upper=10.0)],
        scenarios=_design_scenario(["x"]),
    )
    assert check_design_variable_has_default(parsed) == []


def test_non_design_var_missing_default_is_ok():
    # Coupling / non-design variables do not need a default.
    parsed = _make(
        disciplines={"d": _disc(inputs=["x"], outputs=["y"])},
        variables=[_var("x")],  # no default, not a design variable
        scenarios=_design_scenario([]),
    )
    assert check_design_variable_has_default(parsed) == []


# -- check_module_name_collisions ---------------------------------------------


def test_scenario_module_collides_with_discipline_base_module():
    parsed = _make(
        disciplines={"drag": _disc(outputs=["y"])},
        scenarios={"DragBase": _scenario(["drag"])},
    )
    (violation,) = check_module_name_collisions(parsed)
    assert "drag_base.py" in violation.message
    assert "'Drag'" in violation.message
    assert "'DragBase'" in violation.message


def test_scenario_named_variables_collides_with_variables_module():
    parsed = _make(
        disciplines={"d": _disc(outputs=["y"])},
        scenarios={"Variables": _scenario(["d"])},
    )
    (violation,) = check_module_name_collisions(parsed)
    assert "variables.py" in violation.message


def test_same_class_name_is_left_to_the_class_name_check():
    parsed = _make(
        disciplines={"my_disc": _disc(outputs=["f"]), "my disc": _disc(outputs=["g"])}
    )
    assert check_module_name_collisions(parsed) == []


def test_distinct_modules_pass():
    parsed = _make(
        disciplines={"Drag": _disc(outputs=["y"]), "Lift": _disc(outputs=["z"])},
        scenarios={"Mission": _scenario(["Drag", "Lift"])},
    )
    assert check_module_name_collisions(parsed) == []


def test_scenario_variable_hiding_a_constructor_is_rejected():
    parsed = _make(
        disciplines={"d": _disc(outputs=["y"])},
        scenarios={
            "Root": _scenario(["ConstructRoot"]),
            "ConstructRoot": _scenario(["d"]),
        },
    )
    (violation,) = check_executor_name_collisions(parsed)
    assert "'ConstructRoot'" in violation.message
    assert "'Root'" in violation.message
    assert "construct_root" in violation.message


def test_scenarios_sharing_an_executor_variable_are_rejected():
    # The settings variable of "X" is the scenario variable of "XFormulation".
    parsed = _make(
        disciplines={"d": _disc(outputs=["y"])},
        scenarios={"X": _scenario(["XFormulation"]), "XFormulation": _scenario(["d"])},
    )
    (violation,) = check_executor_name_collisions(parsed)
    assert "'X'" in violation.message
    assert "'XFormulation'" in violation.message
    assert "x_formulation" in violation.message


def test_top_level_scenarios_have_executors_of_their_own():
    # "X" and "XFormulation" both use x_formulation, but each is top-level, so
    # each gets its own executor.
    parsed = _make(
        disciplines={"d": _disc(outputs=["y"])},
        scenarios={"X": _scenario(["d"]), "XFormulation": _scenario(["d"])},
    )
    assert check_executor_name_collisions(parsed) == []


def test_clash_in_a_shared_sub_scenario_is_reported_once():
    parsed = _make(
        disciplines={"d": _disc(outputs=["y"]), "e": _disc(outputs=["z"])},
        scenarios={
            "X": _scenario(["d"]),
            "XFormulation": _scenario(["e"]),
            "Root": _scenario(["X", "XFormulation"]),
            "Other": _scenario(["X", "XFormulation"]),
        },
    )
    (violation,) = check_executor_name_collisions(parsed)
    assert "x_formulation" in violation.message


def test_distinct_executor_names_pass():
    parsed = _make(
        disciplines={"d": _disc(outputs=["y"])},
        scenarios={"Root": _scenario(["Sub"]), "Sub": _scenario(["d"])},
    )
    assert check_executor_name_collisions(parsed) == []


# -- check_normalized_name_collisions -----------------------------------------


def test_discipline_name_collision():
    # "my_disc" and "my disc" both pascalify to "MyDisc"
    parsed = _make(
        disciplines={
            "my_disc": _disc(outputs=["f"]),
            "my disc": _disc(outputs=["g"]),
        }
    )
    violations = check_normalized_name_collisions(parsed)
    assert any("Discipline" in v.message for v in violations)
    assert [(v.code, v.loc) for v in violations] == [
        (DiagnosticCode.NAME_COLLISION, 'disciplines."my disc"')
    ]


def test_variable_name_collision():
    # "my var" and "my_var" both slugify to "my_var"
    parsed = _make(
        disciplines={"d": _disc(outputs=["f"])},
        variables=[_var("my var"), _var("my_var")],
    )
    violations = check_normalized_name_collisions(parsed)
    assert any("Variable" in v.message for v in violations)


def test_no_name_collisions():
    parsed = _make(
        disciplines={
            "drag": _disc(outputs=["f"]),
            "power": _disc(inputs=["f"], outputs=["g"]),
        }
    )
    assert check_normalized_name_collisions(parsed) == []


def test_exact_duplicate_is_left_to_the_duplicate_check():
    parsed = _make(variables=[_var("x"), _var("x")])
    assert check_normalized_name_collisions(parsed) == []


# -- check_sub_scenario_single_objective --------------------------------------


def _nested(sub_objectives, *, y_dimension=1):
    """A root scenario ``root`` nesting a sub-scenario ``sub``."""
    return _make(
        disciplines={
            "d": _disc(inputs=["x", "z"], outputs=["y", "w"]),
            "e": _disc(inputs=["y"], outputs=["obj"]),
        },
        variables=[
            _var("x"),
            _var("z"),
            _var("y", dimension=y_dimension),
            _var("w"),
            _var("obj"),
        ],
        scenarios={
            "sub": TomlScenario(
                design_variables=["z"],
                disciplines=["d"],
                objectives=[TomlObjective(variable=v) for v in sub_objectives],
            ),
            "root": TomlScenario(
                design_variables=["x"],
                disciplines=["sub", "e"],
                objectives=[TomlObjective(variable="obj"), TomlObjective(variable="w")],
            ),
        },
    )


def test_root_scenario_may_have_several_objectives():
    assert check_sub_scenario_single_objective(_nested(["y"])) == []


def test_sub_scenario_with_several_objectives_is_invalid():
    violations = check_sub_scenario_single_objective(_nested(["y", "w"]))
    assert violations == [
        Diagnostic(
            DiagnosticCode.MULTI_OBJECTIVE_SUB_SCENARIO,
            "Scenario 'sub' is a sub-scenario with 2 objectives; only a root "
            "scenario can have more than one objective.",
            loc="scenarios.sub.objectives",
        )
    ]


def test_sub_scenario_with_vector_objective_is_invalid():
    violations = check_sub_scenario_single_objective(_nested(["y"], y_dimension=3))
    assert violations == [
        Diagnostic(
            DiagnosticCode.MULTI_OBJECTIVE_SUB_SCENARIO,
            "Scenario 'sub' is a sub-scenario whose objective 'y' has dimension 3; "
            "only a root scenario can have a vector objective.",
            loc="scenarios.sub.objectives[0].variable",
        )
    ]


def test_root_scenario_may_have_vector_objective():
    parsed = _make(
        disciplines={"d": _disc(inputs=["x"], outputs=["y"])},
        variables=[_var_with_default("x", 1.0), _var("y", dimension=3)],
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
    assert check_sub_scenario_single_objective(_nested(["unknown"])) == []


def test_every_objective_reference_is_checked():
    parsed = _make(
        disciplines={"d": _disc(inputs=["x"], outputs=["y"])},
        variables=[_var("x"), _var("y")],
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


def test_scenario_needs_an_objective():
    with pytest.raises(ValidationError):
        TomlScenario(design_variables=["x"], disciplines=["d"], objectives=[])


# -- check_orphan_variables ---------------------------------------------------


def test_orphan_variable_detected():
    parsed = _make(
        disciplines={"d": _disc(inputs=["x"], outputs=["y"])},
        variables=[_var("x"), _var("y"), _var("orphan")],
    )
    violations = check_orphan_variables(parsed)
    assert any("orphan" in v.message for v in violations)


def test_no_orphan_when_used_as_design_var():
    parsed = _make(
        disciplines={"d": _disc(inputs=["x"], outputs=["y"])},
        variables=[_var("x"), _var("y"), _var("dv")],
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
    parsed = _make(
        disciplines={"d": _disc(inputs=["x"], outputs=["y"])},
        variables=[_var("x"), _var("y")],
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
    parsed = _make(
        disciplines={"d": _disc(inputs=["x"], outputs=["y", "c"])},
        variables=[_var("x"), _var("y"), _var("c")],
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
    parsed = _make(
        disciplines={"d": _disc(inputs=["x"], outputs=["y", "obs"])},
        variables=[_var("x"), _var("y"), _var("obs")],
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
    parsed = _make(
        disciplines={"d": _disc(inputs=["x"], outputs=["y"])},
        variables=[_var("x"), _var("y")],
    )
    assert check_orphan_variables(parsed) == []


# -- check_discipline_inputs ---------------------------------------------------


def test_discipline_no_inputs_is_error():
    parsed = _make(disciplines={"sink": _disc(inputs=[], outputs=["f"])})
    violations = check_discipline_inputs(parsed)
    assert any("sink" in v.message for v in violations)
    assert any("input" in v.message.lower() for v in violations)


def test_discipline_with_inputs_ok():
    parsed = _make(disciplines={"d": _disc(inputs=["x"], outputs=["y"])})
    assert check_discipline_inputs(parsed) == []


# -- check_discipline_outputs --------------------------------------------------


def test_discipline_no_outputs_is_warning():
    parsed = _make(disciplines={"source": _disc(inputs=["x"], outputs=[])})
    warnings = check_discipline_outputs(parsed)
    assert any("source" in w.message for w in warnings)
    assert any("output" in w.message.lower() for w in warnings)


def test_discipline_with_outputs_no_warning():
    parsed = _make(disciplines={"d": _disc(inputs=["x"], outputs=["y"])})
    assert check_discipline_outputs(parsed) == []


def test_run_all_discipline_no_outputs_is_warning_not_error():
    parsed = _make(
        disciplines={
            "d": _disc(inputs=["x"], outputs=["y"]),
            "sink": _disc(inputs=["y"], outputs=[]),
        },
        variables=[_var("x"), _var("y")],
    )
    errors, warnings = run_all(parsed)
    assert not any("sink" in e.message for e in errors)
    assert any("sink" in w.message for w in warnings)


def test_valid_toml_with_warning_returns_non_empty_warnings(tmp_path):
    """A discipline with no outputs produces a warning, not an error (pipeline-level)."""
    p = tmp_path / "problem.toml"
    p.write_text(
        '[disciplines.drag]\ninputs = ["h"]\noutputs = ["duty_cycle"]\n'
        '[disciplines.sink]\ninputs = ["duty_cycle"]\noutputs = []\n\n'
        '[[variables]]\nname = "h"\nunit = "m"\ndata_type = "real"\ndimension = 1\n\n'
        '[[variables]]\nname = "duty_cycle"\nunit = "-"\ndata_type = "real"\ndimension = 1\n'
    )
    from gemseo_gantry.validation import ValidationResult, validate_toml

    result = validate_toml(p)
    assert isinstance(result, ValidationResult)
    assert result.problem is not None
    assert any("sink" in w.message for w in result.warnings)


# -- check_design_variable_not_output -----------------------------------------


def test_design_var_is_discipline_output_error():
    parsed = _make(
        disciplines={
            "d": _disc(inputs=["u"], outputs=["x", "y"]),
        },
        variables=[_var("x"), _var("y"), _var("u")],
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
    parsed = _make(
        disciplines={"d": _disc(inputs=["x"], outputs=["y"])},
        variables=[_var("x"), _var("y")],
        scenarios={
            "s": TomlScenario(
                design_variables=["x"],
                disciplines=["d"],
                objectives=[TomlObjective(variable="y")],
            )
        },
    )
    assert check_design_variable_not_output(parsed) == []


# -- check_generatable_names ---------------------------------------------------


def test_generatable_names_ok():
    parsed = _make(
        disciplines={"Drag Polar": _disc()},
        variables=[_var("x"), _var("class"), _var("x2")],
        scenarios={"Root": _scenario(["Drag Polar"])},
    )
    assert check_generatable_names(parsed) == []


def test_discipline_and_scenario_names_without_letters_rejected():
    parsed = _make(disciplines={"-": _disc()}, scenarios={"__": _scenario(["-"])})
    errors = check_generatable_names(parsed)
    assert len(errors) == 2
    assert "Discipline name '-'" in errors[0].message
    assert "Scenario name '__'" in errors[1].message


def test_variable_name_without_letters_rejected():
    errors = check_generatable_names(_make(variables=[_var("_")]))
    assert len(errors) == 1
    assert "Variable name '_' has no letters or digits" in errors[0].message


def test_variable_name_starting_with_digit_rejected():
    errors = check_generatable_names(_make(variables=[_var("2nd stage")]))
    assert len(errors) == 1
    assert "starts with a digit" in errors[0].message


def test_variable_name_read_by_the_grammars_rejected():
    errors = check_generatable_names(_make(variables=[_var("np"), _var("str")]))
    assert len(errors) == 2
    assert all("grammar or IO classes already use" in e.message for e in errors)


def test_variable_name_clashing_with_base_model_rejected():
    errors = check_generatable_names(
        _make(
            variables=[
                _var("model_config"),
                _var("model dump"),
                _var("copy"),
                _var("model_validate_x"),
            ]
        )
    )
    assert len(errors) == 4
    assert all("BaseModel" in e.message for e in errors)


def test_run_all_reports_ungeneratable_names_alone():
    # The other checks normalize names, which would fail on "-".
    parsed = _make(disciplines={"-": _disc()}, variables=[_var("x")])
    errors, warnings = run_all(parsed)
    assert len(errors) == 1
    assert "Discipline name '-'" in errors[0].message
    assert warnings == []


# -- run_all -------------------------------------------------------------------


def test_run_all_returns_errors_and_warnings():
    parsed = _make(
        disciplines={
            "drag": _disc(inputs=["h"], outputs=["duty_cycle"]),
            "power": _disc(inputs=["h"], outputs=["duty_cycle"]),  # double output
        },
        scenarios={
            "vleo": _scenario(["drag", "power", "ghost"], "duty_cycle")
        },  # ghost missing
    )
    errors, _ = run_all(parsed)
    assert any("duty_cycle" in v.message for v in errors)
    assert any("ghost" in v.message for v in errors)


def test_run_all_includes_sub_scenario_objective_violations():
    errors, _ = run_all(_nested(["y", "w"]))
    assert any("only a root scenario" in e.message for e in errors)


# -- check_missing_units ------------------------------------------------------


def test_check_missing_units_no_warning_when_unit_set():
    parsed = _make(
        disciplines={"d": _disc(inputs=["x"], outputs=["y"])},
        variables=[_var("x", unit="m"), _var("y", unit="km")],
    )
    assert check_missing_units(parsed) == []


def test_check_missing_units_warns_when_unit_is_none():
    v = TomlVariable(name="x", data_type="real", dimension=1)  # unit=None
    parsed = _make(
        disciplines={"d": _disc(inputs=["x"])},
        variables=[v],
    )
    warnings = check_missing_units(parsed)
    assert len(warnings) == 1
    assert "x" in warnings[0].message
    assert "unit" in warnings[0].message


def test_check_missing_units_empty_string_suppresses_warning():
    v = TomlVariable(name="x", unit="", data_type="real", dimension=1)
    parsed = _make(
        disciplines={"d": _disc(inputs=["x"])},
        variables=[v],
    )
    assert check_missing_units(parsed) == []


def test_run_all_missing_unit_goes_to_warnings_not_errors():
    v = TomlVariable(name="x", data_type="real", dimension=1)  # unit=None
    parsed = _make(
        disciplines={"d": _disc(inputs=["x"], outputs=["y"])},
        variables=[v, _var("y")],
    )
    errors, warnings = run_all(parsed)
    assert not any("unit" in e.message for e in errors)
    assert any("unit" in w.message for w in warnings)


# -- check_equal_bounds ---------------------------------------------------------


def test_equal_bounds_warn():
    parsed = _make(variables=[_var("x", lower_bound=1.0, upper_bound=1.0)])
    warnings = check_equal_bounds(parsed)
    assert len(warnings) == 1
    assert "'x'" in warnings[0].message
    assert "constant" in warnings[0].message


def test_one_pinned_component_warns():
    parsed = _make(
        variables=[
            _var("z", dimension=2, lower_bound=[0.0, 1.0], upper_bound=[5.0, 1.0])
        ]
    )
    assert len(check_equal_bounds(parsed)) == 1


def test_scalar_bound_against_list_bound():
    parsed = _make(
        variables=[_var("z", dimension=2, lower_bound=1.0, upper_bound=[1.0, 2.0])]
    )
    assert len(check_equal_bounds(parsed)) == 1


def test_distinct_or_missing_bounds_are_fine():
    parsed = _make(
        variables=[
            _var("x", lower_bound=0.0, upper_bound=1.0),
            _var("w", lower_bound=1.0),
        ]
    )
    assert check_equal_bounds(parsed) == []


def test_run_all_reports_equal_bounds_as_a_warning():
    parsed = _make(
        disciplines={"d": _disc(inputs=["x"], outputs=["y"])},
        variables=[_var("x", lower_bound=1.0, upper_bound=1.0), _var("y")],
    )
    errors, warnings = run_all(parsed)
    assert not any("equals upper_bound" in e.message for e in errors)
    assert any("equals upper_bound" in w.message for w in warnings)


# -- check_supported: nesting depth --------------------------------------------


def test_nesting_two_levels_deep_is_not_supported():

    def scenario(*disciplines):
        return TomlScenario(
            design_variables=[],
            disciplines=list(disciplines),
            objectives=[TomlObjective(variable="y")],
        )

    parsed = _make(
        disciplines={"d": _disc(inputs=["x"], outputs=["y"])},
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


# -- check_supported: variable types --------------------------------------------


@pytest.mark.parametrize("data_type", ["discrete", "catalog", "random"])
def test_variable_type_gantry_cannot_generate_is_not_supported(data_type):
    parsed = _make(variables=[_var("x", data_type=data_type)])
    [diagnostic] = check_supported(parsed)
    assert diagnostic.code == DiagnosticCode.UNSUPPORTED
    assert f"data_type '{data_type}'" in diagnostic.message
    assert diagnostic.loc == "variables[0].data_type"


@pytest.mark.parametrize("data_type", ["real", "integer", "categorical"])
def test_variable_type_gantry_generates_is_supported(data_type):
    assert check_supported(_make(variables=[_var("x", data_type=data_type)])) == []


# -- categorical variables --------------------------------------------------------


def _categorical(name="m", **settings):
    fields = {"categories": ["a", "b"], "default_value": "a"} | settings
    return TomlVariable(name=name, unit="", data_type="categorical", **fields)


def test_valid_categorical_variable_passes():
    assert check_variable_type_settings(_make(variables=[_categorical()])) == []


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
    errors = check_variable_type_settings(_make(variables=[_categorical(**settings)]))
    assert len(errors) == 1
    assert message in errors[0].message


def test_categories_on_a_numeric_variable_rejected():
    var = TomlVariable(name="x", unit="m", categories=["a"])
    errors = check_variable_type_settings(_make(variables=[var]))
    assert [e.message for e in errors] == [
        "Variable 'x': categories only apply to data_type 'categorical', not 'real'."
    ]


def test_string_default_on_a_numeric_variable_rejected():
    var = TomlVariable(name="x", unit="m", default_value="a")
    errors = check_variable_type_settings(_make(variables=[var]))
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
        _make(variables=[_categorical()], scenarios={"s": scenario})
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
            _make(variables=[_categorical()], scenarios={"s": scenario})
        )
        == []
    )


def _categorical_scenario(*design_variables):
    return TomlScenario(
        design_variables=list(design_variables),
        disciplines=["d"],
        objectives=[TomlObjective(variable="y")],
    )


def test_categorical_design_variable_needs_no_default():
    parsed = _make(
        variables=[_categorical(default_value=None)],
        scenarios={"s": _categorical_scenario("m")},
    )
    assert check_design_variable_has_default(parsed) == []


def test_unbounded_design_variable_next_to_a_categorical_one_warns():
    parsed = _make(
        variables=[_categorical(), _var("x"), _var("b", lower_bound=0, upper_bound=1)],
        scenarios={"s": _categorical_scenario("m", "x", "b")},
    )
    warnings = check_categorical_scenario_bounds(parsed)
    assert len(warnings) == 1
    assert "['x']" in warnings[0].message


def test_unbounded_design_variable_without_a_categorical_one_passes():
    parsed = _make(variables=[_var("x")], scenarios={"s": _categorical_scenario("x")})
    assert check_categorical_scenario_bounds(parsed) == []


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
    parsed = _make(
        variables=[_categorical(), _var("y", dimension=dimension), _var("z")],
        scenarios={"s": scenario},
    )
    errors = check_categorical_single_objective(parsed)
    assert bool(errors) is rejected


def test_run_all_reports_a_reference_without_letters_alone():
    parsed = _make(
        disciplines={"d": _disc(inputs=["x"], outputs=["y"])},
        variables=[_var("x"), _var("y")],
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


def test_categorical_checks_report_their_codes_and_locations():
    scenario = TomlScenario(
        design_variables=["m", "x"],
        disciplines=["d"],
        objectives=[TomlObjective(variable="y"), TomlObjective(variable="m")],
    )
    parsed = _make(
        variables=[_categorical(lower_bound=0.0), _var("x"), _var("y")],
        scenarios={"s": scenario},
    )
    found = [
        (d.code, d.loc)
        for check in (
            check_variable_type_settings,
            check_categorical_scenario_roles,
            check_categorical_single_objective,
            check_categorical_scenario_bounds,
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
        _make(variables=[_categorical(categories=["a", "a\0"])])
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
    parsed = _make(
        variables=[
            _categorical(),
            _var("x", dimension=2, lower_bound=lower, upper_bound=upper),
        ],
        scenarios={"s": _categorical_scenario("m", "x")},
    )
    assert bool(check_categorical_scenario_bounds(parsed)) is warns
