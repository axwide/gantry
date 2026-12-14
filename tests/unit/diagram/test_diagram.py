from pathlib import Path

import pytest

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
