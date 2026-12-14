import pytest

from gemseo_gantry.model.data_model import (
    Discipline,
    FormulationType,
    Objective,
    ProblemDefinition,
    Scenario,
    Variable,
)


def test_scenario_objectives_keep_their_order_and_sense():
    from gemseo_gantry.model.data_model import Objective, Scenario

    s = Scenario(
        name="S",
        module="s",
        design_variables=["x"],
        disciplines=["D"],
        objectives=[Objective(variable="x", maximize=True)],
        constraints=[],
    )
    assert s.objectives[0].variable == "x"
    assert s.objectives[0].maximize is True


def test_variable_rejects_leading_digit_name():
    from pydantic import ValidationError

    from gemseo_gantry.model.data_model import Variable

    with pytest.raises(ValidationError, match="valid Python identifier"):
        Variable(name="3dof", unit="m", data_type="real", dimension=1)


def test_variable_rejects_keyword_name():
    from pydantic import ValidationError

    from gemseo_gantry.model.data_model import Variable

    with pytest.raises(ValidationError, match="valid Python identifier"):
        Variable(name="class", unit="m", data_type="real", dimension=1)


def test_variable_rejects_empty_name():
    from pydantic import ValidationError

    from gemseo_gantry.model.data_model import Variable

    with pytest.raises(ValidationError, match="valid Python identifier"):
        Variable(name="", unit="m", data_type="real", dimension=1)


def test_discipline_rejects_leading_digit_name():
    from pydantic import ValidationError

    from gemseo_gantry.model.data_model import Discipline

    with pytest.raises(ValidationError, match="valid Python identifier"):
        Discipline(name="3DofModel", module="_3_dof_model")


def test_variable_accepts_sanitized_name():
    from gemseo_gantry.model.data_model import Variable

    v = Variable(name="_3dof", unit="m", data_type="real", dimension=1)
    assert v.name == "_3dof"


def test_problem_definition_without_explicit_relations():
    """ProblemDefinition should derive relations from disciplines automatically."""
    from gemseo_gantry.model.data_model import Discipline, ProblemDefinition, Variable

    variables = [
        Variable(
            name="x", unit="m", data_type="real", dimension=1, is_design_variable=True
        ),
        Variable(name="y", unit="m", data_type="real", dimension=1),
    ]
    disciplines = [
        Discipline(name="disc1", module="disc1", inputs=["x"], outputs=["y"])
    ]
    problem = ProblemDefinition(variables=variables, disciplines=disciplines)
    assert problem.relations == {
        "x": {"input": ["disc1"], "output": []},
        "y": {"input": [], "output": ["disc1"]},
    }


def test_problem_definition_accepts_any_structure():
    """ProblemDefinition is a pure data structure with no validation logic."""
    from gemseo_gantry.model.data_model import Discipline, ProblemDefinition, Variable

    variables = [
        Variable(
            name="x", unit="m", data_type="real", dimension=1, is_design_variable=True
        ),
        Variable(name="y", unit="m", data_type="real", dimension=1),
        Variable(name="z", unit="m", data_type="real", dimension=1),
    ]
    disciplines = [
        Discipline(name="disc1", module="disc1", inputs=["x", "z"], outputs=["y"]),
        Discipline(name="disc2", module="disc2", inputs=["y"], outputs=["z"]),
    ]
    problem = ProblemDefinition(variables=variables, disciplines=disciplines)
    assert len(problem.variables) == 3
    assert len(problem.disciplines) == 2


def test_variable_is_design_variable_flag():
    """Variable.is_design_variable defaults to False and can be set to True."""
    from gemseo_gantry.model.data_model import Variable

    dv = Variable(
        name="x",
        unit="m",
        data_type="real",
        dimension=1,
        lower_bound=0.0,
        upper_bound=10.0,
        default_value=5.0,
        is_design_variable=True,
    )
    assert dv.is_design_variable is True
    assert dv.lower_bound == 0.0
    assert dv.upper_bound == 10.0
    assert dv.default_value == 5.0

    plain = Variable(name="y", unit="m", data_type="real", dimension=1)
    assert plain.is_design_variable is False


def test_design_variables_property():
    """design_variables returns the variables with is_design_variable=True."""
    from gemseo_gantry.model.data_model import Discipline, ProblemDefinition, Variable

    variables = [
        Variable(
            name="x",
            unit="m",
            data_type="real",
            dimension=1,
            lower_bound=0.0,
            upper_bound=10.0,
            default_value=5.0,
            is_design_variable=True,
        ),
        Variable(name="y", unit="m", data_type="real", dimension=1),
    ]
    disciplines = [
        Discipline(name="disc1", module="disc1", inputs=["x"], outputs=["y"])
    ]
    problem = ProblemDefinition(variables=variables, disciplines=disciplines)

    assert [var.name for var in problem.design_variables] == ["x"]


def test_design_variables_empty_when_none_flagged():
    """design_variables is empty when no variables are flagged as design variables."""
    from gemseo_gantry.model.data_model import Discipline, ProblemDefinition, Variable

    variables = [Variable(name="y", unit="m", data_type="real", dimension=1)]
    disciplines = [
        Discipline(name="disc1", module="disc1", inputs=["y"], outputs=["y"])
    ]
    problem = ProblemDefinition(variables=variables, disciplines=disciplines)
    assert problem.design_variables == []


def test_scenario_has_formulation_field():
    """Scenario model should have a formulation field to specify explicit formulations."""
    from gemseo_gantry.model.data_model import Scenario

    assert "formulation" in Scenario.model_fields


def test_multiple_scenarios_valid():
    """ProblemDefinition accepts a list of scenarios."""
    from gemseo_gantry.model.data_model import (
        Discipline,
        Objective,
        ProblemDefinition,
        Scenario,
        Variable,
    )

    variables = [Variable(name="x", unit="m", data_type="real", dimension=1)]
    disciplines = [
        Discipline(name="D1", module="d1", inputs=["x"], outputs=["x"]),
        Discipline(name="D2", module="d2", inputs=["x"], outputs=["x"]),
    ]
    s1 = Scenario(
        name="ScenarioA",
        module="scenario_a",
        design_variables=["x"],
        disciplines=["D1"],
        objectives=[Objective(variable="x", maximize=False)],
        constraints=[],
    )
    s2 = Scenario(
        name="ScenarioB",
        module="scenario_b",
        design_variables=["x"],
        disciplines=["D2"],
        objectives=[Objective(variable="x", maximize=False)],
        constraints=[],
    )
    problem = ProblemDefinition(
        variables=variables, disciplines=disciplines, scenarios=[s1, s2]
    )
    assert len(problem.scenarios) == 2
    assert problem.scenarios[0].name == "ScenarioA"
    assert problem.scenarios[1].name == "ScenarioB"


def test_variable_accepts_integer_data_type():
    from gemseo_gantry.model.data_model import DataType, Variable

    v = Variable(name="n", unit="", data_type="integer", dimension=1)
    assert v.data_type == DataType.INTEGER


def test_variable_rejects_unknown_data_type():
    from pydantic import ValidationError

    from gemseo_gantry.model.data_model import Variable

    with pytest.raises(ValidationError):
        Variable(name="x", unit="m", data_type="bogus", dimension=1)


def test_constraint_type_eq() -> None:
    """Constraint.constraint_type returns 'eq' when operator is '=' (line 50)."""
    from gemseo_gantry.model.data_model import Constraint

    c = Constraint(variable="x", operator="=", value=0.0)
    assert c.constraint_type == "eq"


def test_constraint_type_ineq() -> None:
    from gemseo_gantry.model.data_model import Constraint

    c = Constraint(variable="x", operator="<", value=0.0)
    assert c.constraint_type == "ineq"


def test_scenario_references_other_scenario_as_discipline():
    """BiLevel: a scenario may list other scenario names as disciplines."""
    from gemseo_gantry.model.data_model import (
        Discipline,
        Objective,
        ProblemDefinition,
        Scenario,
        Variable,
    )

    variables = [Variable(name="x", unit="m", data_type="real", dimension=1)]
    disciplines = [Discipline(name="D1", module="d1", inputs=["x"], outputs=["x"])]
    sub = Scenario(
        name="ScenarioA",
        module="scenario_a",
        design_variables=["x"],
        disciplines=["D1"],
        objectives=[Objective(variable="x", maximize=False)],
        constraints=[],
    )
    system = Scenario(
        name="ScenarioSystem",
        module="scenario_system",
        design_variables=["x"],
        disciplines=["ScenarioA"],  # references sub-scenario by name
        objectives=[Objective(variable="x", maximize=False)],
        constraints=[],
    )
    # Should not raise - model is a pure data structure with no discipline reference checks
    problem = ProblemDefinition(
        variables=variables, disciplines=disciplines, scenarios=[sub, system]
    )
    assert len(problem.scenarios) == 2
    assert problem.scenarios[1].disciplines == ["ScenarioA"]


def test_variable_accepts_list_bounds_and_default():
    from gemseo_gantry.model.data_model import Variable

    v = Variable(
        name="x",
        data_type="real",
        dimension=3,
        lower_bound=[0.0, 1.0, 2.0],
        upper_bound=[10.0, 11.0, 12.0],
        default_value=[1.0, 2.0, 3.0],
    )
    assert v.lower_bound == [0.0, 1.0, 2.0]
    assert v.upper_bound == [10.0, 11.0, 12.0]
    assert v.default_value == [1.0, 2.0, 3.0]


def test_default_values_broadcasts_scalar():
    from gemseo_gantry.model.data_model import Variable

    v = Variable(name="x", data_type="real", dimension=2, default_value=1.5)
    assert v.default_values() == [1.5, 1.5]


def test_default_values_broadcasts_one_element_list():
    from gemseo_gantry.model.data_model import Variable

    v = Variable(name="x", data_type="real", dimension=3, default_value=[1.5])
    assert v.default_values() == [1.5, 1.5, 1.5]


def test_default_values_none_stays_none():
    from gemseo_gantry.model.data_model import Variable

    v = Variable(name="x", data_type="real", dimension=2)
    assert v.default_values() is None


def test_data_types_are_gemseo_variable_types():
    """The TOML takes exactly the variable types GEMSEO knows, by the same names."""
    from gemseo.enum import VariableType

    from gemseo_gantry.model.data_model import DataType

    assert {member.value for member in DataType} == {
        member.value for member in VariableType
    }


def _scenario(
    name, disciplines, design_variables=("x",), objective="obj", formulation=None
):
    return Scenario(
        name=name,
        module=name.lower(),
        design_variables=list(design_variables),
        disciplines=list(disciplines),
        formulation=formulation,
        objectives=[Objective(variable=objective)],
        constraints=[],
    )


def _problem(scenarios):
    return ProblemDefinition(
        variables=[Variable(name="x", data_type="real", dimension=1)],
        disciplines=[
            Discipline(name="DiscA", module="disc_a", inputs=["x"], outputs=["obj"])
        ],
        scenarios=scenarios,
    )


def test_leaf_scenario_defaults_to_mdf():
    leaf = _scenario("Leaf", ["DiscA"])
    problem = _problem([leaf])
    assert problem.resolve_formulation(leaf) == FormulationType.MDF


def test_nesting_scenario_defaults_to_bilevel_bcd():
    sub = _scenario("Sub", ["DiscA"])
    root = _scenario("Root", ["DiscA", "Sub"])
    problem = _problem([sub, root])
    assert problem.resolve_formulation(root) == FormulationType.BILEVEL_BCD
    assert problem.resolve_formulation(sub) == FormulationType.MDF


def test_explicit_formulation_wins():
    leaf = _scenario("Leaf", ["DiscA"], formulation=FormulationType.IDF)
    problem = _problem([leaf])
    assert problem.resolve_formulation(leaf) == FormulationType.IDF


def test_sub_and_plain_partition():
    sub = _scenario("Sub", ["DiscA"])
    root = _scenario("Root", ["DiscA", "Sub"])
    problem = _problem([sub, root])
    assert problem.sub_scenario_names_of(root) == ["Sub"]
    assert problem.plain_discipline_names_of(root) == ["DiscA"]
    assert problem.sub_scenario_names == {"Sub"}


def test_root_detection():
    sub = _scenario("Sub", ["DiscA"])
    root = _scenario("Root", ["DiscA", "Sub"])
    problem = _problem([sub, root])
    assert [s.name for s in problem.root_scenarios] == ["Root"]
