from pathlib import Path

import pytest

from gemseo_gantry.diagram.diagram import _build_dummy_scenario, generate_xdsm
from gemseo_gantry.model.data_model import (
    Discipline,
    FormulationType,
    Objective,
    ProblemDefinition,
    Scenario,
    Variable,
)

FIXTURES_DIR = Path(__file__).parent.parent.parent / "fixtures"


@pytest.fixture
def sellar_problem():
    from gemseo_gantry.parser.toml_parser import parse_toml

    return parse_toml(FIXTURES_DIR / "sellar.toml")


def test_generate_n2_creates_file(tmp_path, sellar_problem):
    from gemseo_gantry.diagram import generate_n2

    generate_n2(sellar_problem, tmp_path)

    assert (tmp_path / "n2.pdf").exists()


def test_generate_xdsm_creates_file(tmp_path, sellar_problem):
    from gemseo_gantry.diagram import generate_xdsm

    written = generate_xdsm(sellar_problem, tmp_path)

    assert written == [tmp_path / "xdsm_sellar.html"]
    assert written[0].exists()


def test_generate_xdsm_draws_each_top_level_scenario(tmp_path):
    from gemseo_gantry.diagram import generate_xdsm
    from gemseo_gantry.parser.toml_parser import parse_toml

    problem = parse_toml(FIXTURES_DIR / "sellar_suite.toml")
    written = generate_xdsm(problem, tmp_path)

    assert written == [
        tmp_path / "xdsm_sellar.html",
        tmp_path / "xdsm_sellar_z_only.html",
    ]
    assert all(path.exists() for path in written)


def test_generate_xdsm_raises_without_scenario(tmp_path):
    from gemseo_gantry.diagram import generate_xdsm
    from gemseo_gantry.model.data_model import Discipline, ProblemDefinition

    problem = ProblemDefinition(
        disciplines=[
            Discipline(
                name="Drag", module="drag", inputs=["altitude"], outputs=["drag"]
            )
        ],
        variables=[],
    )

    with pytest.raises(ValueError, match="no scenarios"):
        generate_xdsm(problem, tmp_path)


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
            Variable(name="x", data_type="real", dimension=1),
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


def test_xdsm_renders_without_error(tmp_path: Path):
    # Must not KeyError on the "Sub" name in root.disciplines.
    generate_xdsm(_problem(), tmp_path)
    assert (tmp_path / "xdsm_root.html").is_file()


def test_xdsm_includes_subscenarios():
    # The root is bilevel, so its sub-scenarios must appear in the structure
    # rather than collapsing to the root's plain disciplines.
    problem = _problem()
    disc_map = {d.name: d for d in problem.disciplines}
    scen_map = {s.name: s for s in problem.scenarios}
    scenario = _build_dummy_scenario(
        problem, problem.root_scenarios[0], disc_map, scen_map
    )
    disciplines = scenario.formulation.disciplines
    names = {d.name for d in disciplines}
    # The plain discipline plus the nested sub-scenario are both present.
    assert "DiscB" in names
    assert any(d.name == "Sub" for d in disciplines)


def _two_objective_problem():
    scenario = Scenario(
        name="Root",
        module="root",
        design_variables=["x"],
        disciplines=["DiscA", "DiscB"],
        objectives=[Objective(variable="f1"), Objective(variable="f2", maximize=True)],
        constraints=[],
    )
    return ProblemDefinition(
        variables=[
            Variable(name="x", data_type="real", dimension=1),
            Variable(name="f1", data_type="real", dimension=1),
            Variable(name="f2", data_type="real", dimension=1),
        ],
        disciplines=[
            Discipline(name="DiscA", module="disc_a", inputs=["x"], outputs=["f1"]),
            Discipline(name="DiscB", module="disc_b", inputs=["x"], outputs=["f2"]),
        ],
        scenarios=[scenario],
    )


def test_xdsm_shows_every_objective(tmp_path: Path):
    generate_xdsm(_two_objective_problem(), tmp_path)
    html = (tmp_path / "xdsm_root.html").read_text()
    # The optimizer's output is the stacked objective, fed by both disciplines.
    assert "f1_f2^*" in html
    assert "'from': 'Dis1', 'to': 'Opt', 'name': 'f1'" in html
    assert "'from': 'Dis2', 'to': 'Opt', 'name': 'f2'" in html


def test_xdsm_of_a_scenario_without_an_objective_shows_its_observables(tmp_path: Path):
    problem = _two_objective_problem()
    [root] = problem.scenarios
    root.objectives = []
    root.observables = ["f1"]
    generate_xdsm(problem, tmp_path)
    html = (tmp_path / "xdsm_root.html").read_text()
    assert "'from': 'Dis1', 'to': 'Opt', 'name': 'f1'" in html
    # Computed, but not recorded.
    assert "'from': 'Dis2', 'to': 'Opt'" not in html
