from pathlib import Path

from gemseo_gantry.generator.scaffold_generator import generate_scenario_executor
from gemseo_gantry.model.data_model import (
    Discipline,
    FormulationType,
    Objective,
    ProblemDefinition,
    Scenario,
    Variable,
)


def _problem():
    sub = Scenario(
        name="Sub",
        module="sub",
        design_variables=["x"],
        disciplines=["DiscA"],
        objective=Objective(variable="sub_obj"),
        constraints=[],
    )
    root = Scenario(
        name="Root",
        module="root",
        design_variables=["x"],
        disciplines=["DiscB", "Sub"],
        formulation=FormulationType.BILEVEL_BCD,
        objective=Objective(variable="obj"),
        constraints=[],
    )
    return ProblemDefinition(
        variables=[
            Variable(
                name="x",
                data_type="float",
                dimension=1,
                lower_bound=0.0,
                upper_bound=1.0,
                default_value=0.5,
            ),
            Variable(name="sub_obj", data_type="float", dimension=1),
            Variable(name="obj", data_type="float", dimension=1),
        ],
        disciplines=[
            Discipline(
                name="DiscA", module="disc_a", inputs=["x"], outputs=["sub_obj"]
            ),
            Discipline(name="DiscB", module="disc_b", inputs=["x"], outputs=["obj"]),
        ],
        scenarios=[sub, root],
    )


def test_only_root_gets_executor(tmp_path: Path):
    (tmp_path / "lib").mkdir()
    (tmp_path / "lib" / "__init__.py").touch()
    out = generate_scenario_executor(
        _problem(),
        tmp_path,
        lib_dir=tmp_path / "lib",
        disciplines_dir=tmp_path / "lib",
    )
    written = {p.path.name for p in out}
    assert "execute_root.py" in written
    assert "execute_sub.py" not in written


def test_executor_wires_subscenarios(tmp_path: Path):
    (tmp_path / "lib").mkdir()
    (tmp_path / "lib" / "__init__.py").touch()
    generate_scenario_executor(
        _problem(),
        tmp_path,
        lib_dir=tmp_path / "lib",
        disciplines_dir=tmp_path / "lib",
    )
    src = (tmp_path / "execute_root.py").read_text()
    # sub-scenario constructed first, with MDF default + set_algorithm
    assert "construct_sub(" in src
    assert "MDF_Settings()" in src
    assert ".set_algorithm(" in src
    # root constructed with the sub-scenario instance + BCD settings
    assert "construct_root(" in src
    assert "BiLevelBCD_Settings()" in src
    assert "RootSubScenarios(" in src
    # every plain discipline approximates its own Jacobian, sub-scenarios included
    assert "sub_disciplines.DiscA.set_jacobian_approximation()" in src
    assert "root_disciplines.DiscB.set_jacobian_approximation()" in src
    assert "set_differentiation_method" not in src
    # only the root is executed
    assert ".execute(" in src
