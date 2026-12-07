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
        objectives=[Objective(variable="sub_obj")],
        constraints=[],
    )
    root = Scenario(
        name="Root",
        module="root",
        design_variables=["x"],
        disciplines=["DiscB", "Sub"],
        formulation=FormulationType.BILEVEL_BCD,
        objectives=[Objective(variable="obj")],
        constraints=[],
    )
    return ProblemDefinition(
        variables=[
            Variable(
                name="x",
                data_type="real",
                dimension=1,
                lower_bound=0.0,
                upper_bound=1.0,
                default_value=0.5,
            ),
            Variable(name="sub_obj", data_type="real", dimension=1),
            Variable(name="obj", data_type="real", dimension=1),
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
    # only the root is executed
    assert ".execute(" in src


def _with_root_objectives(problem, *objectives):
    root = next(s for s in problem.scenarios if s.name == "Root")
    root.objectives = [Objective(variable=v) for v in objectives]
    return problem


def _single_level(*objectives, f1_dimension=1):
    return ProblemDefinition(
        variables=[
            Variable(
                name="x",
                data_type="real",
                dimension=1,
                lower_bound=0.0,
                upper_bound=1.0,
                default_value=0.5,
            ),
            Variable(name="f1", data_type="real", dimension=f1_dimension),
            Variable(name="f2", data_type="real", dimension=1),
        ],
        disciplines=[
            Discipline(name="DiscA", module="disc_a", inputs=["x"], outputs=["f1"]),
            Discipline(name="DiscB", module="disc_b", inputs=["x"], outputs=["f2"]),
        ],
        scenarios=[
            Scenario(
                name="Root",
                module="root",
                design_variables=["x"],
                disciplines=["DiscA", "DiscB"],
                objectives=[Objective(variable=v) for v in objectives],
                constraints=[],
            )
        ],
    )


def _executor(tmp_path: Path, problem) -> str:
    (tmp_path / "lib").mkdir()
    (tmp_path / "lib" / "__init__.py").touch()
    generate_scenario_executor(
        problem, tmp_path, lib_dir=tmp_path / "lib", disciplines_dir=tmp_path / "lib"
    )
    return (tmp_path / "execute_root.py").read_text()


def test_single_objective_root_gets_slsqp(tmp_path: Path):
    src = _executor(tmp_path, _single_level("f1"))
    assert "root_algorithm = SLSQP_Settings(max_iter=3)" in src
    assert "MNBI" not in src


def test_multi_objective_root_gets_mnbi_over_slsqp(tmp_path: Path):
    src = _executor(tmp_path, _single_level("f1", "f2"))
    assert "from gemseo.optimization import MNBI_Settings, SLSQP_Settings" in src
    assert (
        "    # TODO(gantry): placeholder settings\n    root_algorithm = MNBI_Settings("
        in src
    )
    assert "sub_optim_algo_settings=SLSQP_Settings(max_iter=3)" in src
    # MNBI needs more sub-optimizations than the objective has components.
    assert "n_sub_optim=3," in src


def test_three_objectives_get_four_sub_optimizations(tmp_path: Path):
    src = _executor(tmp_path, _single_level("f1", "f2", f1_dimension=2))
    assert "n_sub_optim=4," in src


def test_single_vector_objective_gets_mnbi(tmp_path: Path):
    src = _executor(tmp_path, _single_level("f1", f1_dimension=2))
    assert "root_algorithm = MNBI_Settings(" in src
    assert "n_sub_optim=3," in src


def test_multi_objective_bilevel_root_gets_mnbi_over_cobyqa(tmp_path: Path):
    src = _executor(tmp_path, _with_root_objectives(_problem(), "obj", "x"))
    assert "COBYQA_Settings, MNBI_Settings, SLSQP_Settings" in src
    assert "sub_optim_algo_settings=COBYQA_Settings(max_iter=3)" in src
    # The sub-scenario keeps its single-objective algorithm.
    assert "sub_algorithm = SLSQP_Settings(max_iter=3)" in src
