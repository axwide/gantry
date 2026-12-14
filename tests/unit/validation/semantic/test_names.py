from gemseo_gantry.diagnostics import DiagnosticCode
from gemseo_gantry.validation import semantic
from gemseo_gantry.validation.semantic import (
    check_duplicate_variable_names,
    check_executor_name_collisions,
    check_generatable_names,
    check_module_name_collisions,
    check_normalized_name_collisions,
)
from tests.unit.validation.semantic._problems import (
    base_problem_dict,
    make_discipline,
    make_problem,
    make_scenario,
    make_variable,
    parse_problem,
)


def test_duplicate_variable_name_detected():
    parsed = make_problem(
        disciplines={"d": make_discipline(inputs=["x"], outputs=["y"])},
        variables=[make_variable("x"), make_variable("x")],  # duplicate
    )
    violations = check_duplicate_variable_names(parsed)
    assert any("x" in v.message for v in violations)
    assert any(
        "duplicate" in v.message.lower() or "unique" in v.message.lower()
        for v in violations
    )


def test_no_duplicate_variable_names_ok():
    parsed = make_problem(
        disciplines={"d": make_discipline(inputs=["x"], outputs=["y"])},
        variables=[make_variable("x"), make_variable("y")],
    )
    assert check_duplicate_variable_names(parsed) == []


def test_scenario_module_collides_with_discipline_base_module():
    parsed = make_problem(
        disciplines={"drag": make_discipline(outputs=["y"])},
        scenarios={"DragBase": make_scenario(["drag"])},
    )
    (violation,) = check_module_name_collisions(parsed)
    assert "drag_base.py" in violation.message
    assert "'Drag'" in violation.message
    assert "'DragBase'" in violation.message


def test_scenario_named_variables_collides_with_variables_module():
    parsed = make_problem(
        disciplines={"d": make_discipline(outputs=["y"])},
        scenarios={"Variables": make_scenario(["d"])},
    )
    (violation,) = check_module_name_collisions(parsed)
    assert "variables.py" in violation.message


def test_same_class_name_is_left_to_the_class_name_check():
    parsed = make_problem(
        disciplines={
            "my_disc": make_discipline(outputs=["f"]),
            "my disc": make_discipline(outputs=["g"]),
        }
    )
    assert check_module_name_collisions(parsed) == []


def test_distinct_modules_pass():
    parsed = make_problem(
        disciplines={
            "Drag": make_discipline(outputs=["y"]),
            "Lift": make_discipline(outputs=["z"]),
        },
        scenarios={"Mission": make_scenario(["Drag", "Lift"])},
    )
    assert check_module_name_collisions(parsed) == []


def test_scenario_variable_hiding_a_constructor_is_rejected():
    parsed = make_problem(
        disciplines={"d": make_discipline(outputs=["y"])},
        scenarios={
            "Root": make_scenario(["ConstructRoot"]),
            "ConstructRoot": make_scenario(["d"]),
        },
    )
    (violation,) = check_executor_name_collisions(parsed)
    assert "'ConstructRoot'" in violation.message
    assert "'Root'" in violation.message
    assert "construct_root" in violation.message


def test_scenarios_sharing_an_executor_variable_are_rejected():
    # The settings variable of "X" is the scenario variable of "XFormulation".
    parsed = make_problem(
        disciplines={"d": make_discipline(outputs=["y"])},
        scenarios={
            "X": make_scenario(["XFormulation"]),
            "XFormulation": make_scenario(["d"]),
        },
    )
    (violation,) = check_executor_name_collisions(parsed)
    assert "'X'" in violation.message
    assert "'XFormulation'" in violation.message
    assert "x_formulation" in violation.message


def test_top_level_scenarios_have_executors_of_their_own():
    # "X" and "XFormulation" both use x_formulation, but each is top-level, so
    # each gets its own executor.
    parsed = make_problem(
        disciplines={"d": make_discipline(outputs=["y"])},
        scenarios={"X": make_scenario(["d"]), "XFormulation": make_scenario(["d"])},
    )
    assert check_executor_name_collisions(parsed) == []


def test_clash_in_a_shared_sub_scenario_is_reported_once():
    parsed = make_problem(
        disciplines={
            "d": make_discipline(outputs=["y"]),
            "e": make_discipline(outputs=["z"]),
        },
        scenarios={
            "X": make_scenario(["d"]),
            "XFormulation": make_scenario(["e"]),
            "Root": make_scenario(["X", "XFormulation"]),
            "Other": make_scenario(["X", "XFormulation"]),
        },
    )
    (violation,) = check_executor_name_collisions(parsed)
    assert "x_formulation" in violation.message


def test_distinct_executor_names_pass():
    parsed = make_problem(
        disciplines={"d": make_discipline(outputs=["y"])},
        scenarios={"Root": make_scenario(["Sub"]), "Sub": make_scenario(["d"])},
    )
    assert check_executor_name_collisions(parsed) == []


def test_discipline_name_collision():
    # "my_disc" and "my disc" both pascalify to "MyDisc"
    parsed = make_problem(
        disciplines={
            "my_disc": make_discipline(outputs=["f"]),
            "my disc": make_discipline(outputs=["g"]),
        }
    )
    violations = check_normalized_name_collisions(parsed)
    assert any("Discipline" in v.message for v in violations)
    assert [(v.code, v.loc) for v in violations] == [
        (DiagnosticCode.NAME_COLLISION, 'disciplines."my disc"')
    ]


def test_variable_name_collision():
    # "my var" and "my_var" both slugify to "my_var"
    parsed = make_problem(
        disciplines={"d": make_discipline(outputs=["f"])},
        variables=[make_variable("my var"), make_variable("my_var")],
    )
    violations = check_normalized_name_collisions(parsed)
    assert any("Variable" in v.message for v in violations)


def test_no_name_collisions():
    parsed = make_problem(
        disciplines={
            "drag": make_discipline(outputs=["f"]),
            "power": make_discipline(inputs=["f"], outputs=["g"]),
        }
    )
    assert check_normalized_name_collisions(parsed) == []


def test_exact_duplicate_is_left_to_the_duplicate_check():
    parsed = make_problem(variables=[make_variable("x"), make_variable("x")])
    assert check_normalized_name_collisions(parsed) == []


def test_generatable_names_ok():
    parsed = make_problem(
        disciplines={"Drag Polar": make_discipline()},
        variables=[make_variable("x"), make_variable("class"), make_variable("x2")],
        scenarios={"Root": make_scenario(["Drag Polar"])},
    )
    assert check_generatable_names(parsed) == []


def test_discipline_and_scenario_names_without_letters_rejected():
    parsed = make_problem(
        disciplines={"-": make_discipline()}, scenarios={"__": make_scenario(["-"])}
    )
    errors = check_generatable_names(parsed)
    assert len(errors) == 2
    assert "Discipline name '-'" in errors[0].message
    assert "Scenario name '__'" in errors[1].message


def test_variable_name_without_letters_rejected():
    errors = check_generatable_names(make_problem(variables=[make_variable("_")]))
    assert len(errors) == 1
    assert "Variable name '_' has no letters or digits" in errors[0].message


def test_variable_name_starting_with_digit_rejected():
    errors = check_generatable_names(
        make_problem(variables=[make_variable("2nd stage")])
    )
    assert len(errors) == 1
    assert "starts with a digit" in errors[0].message


def test_variable_name_read_by_the_grammars_rejected():
    errors = check_generatable_names(
        make_problem(variables=[make_variable("np"), make_variable("str")])
    )
    assert len(errors) == 2
    assert all("grammar or IO classes already use" in e.message for e in errors)


def test_variable_name_clashing_with_base_model_rejected():
    errors = check_generatable_names(
        make_problem(
            variables=[
                make_variable("model_config"),
                make_variable("model dump"),
                make_variable("copy"),
                make_variable("model_validate_x"),
            ]
        )
    )
    assert len(errors) == 4
    assert all("BaseModel" in e.message for e in errors)


def test_disjoint_names_flags_clash():
    data = base_problem_dict()
    # a discipline and a scenario both normalize to "DiscA"
    data["disciplines"]["disc_a"] = {"inputs": ["x"], "outputs": ["obj"]}
    data["scenarios"]["disc_a"] = {
        "design_variables": ["x"],
        "disciplines": ["disc_a"],
        "objectives": [{"variable": "obj"}],
    }
    violations = semantic.check_disjoint_discipline_scenario_names(parse_problem(data))
    assert any("DiscA" in v.message for v in violations)


def test_disjoint_names_ok_when_distinct():
    violations = semantic.check_disjoint_discipline_scenario_names(
        parse_problem(base_problem_dict())
    )
    assert violations == []
