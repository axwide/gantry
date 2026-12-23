"""What gantry generates for discrete variables."""

from pathlib import Path

import pytest

_TOML_PATH = Path(__file__).parents[2] / "fixtures" / "discrete.toml"

# One discipline takes a discrete design variable and outputs a discrete
# coupling, so these are the files where a discrete variable shows.
_FILES = [
    "out/lib/design_space.py",
    "out/lib/stock_selector_grammar.py",
    "out/lib/stock_selector_io.py",
    "disciplines/stock_selector.py",
    "execute_plate.py",
    "postprocess_plate.py",
]


@pytest.fixture(scope="module")
def generated(tmp_path_factory):
    from gemseo_gantry.generator.lib_generator import generate_lib
    from gemseo_gantry.generator.scaffold_generator import generate_scaffold
    from gemseo_gantry.parser.toml_parser import parse_toml

    root = tmp_path_factory.mktemp("discrete")
    problem = parse_toml(_TOML_PATH)
    generate_lib(problem, root / "out")
    (root / "out" / "__init__.py").touch()
    generate_scaffold(
        problem,
        disciplines_into=root / "disciplines",
        lib_dir=root / "out" / "lib",
        scripts_dir=root,
    )
    return root


@pytest.mark.parametrize("path", _FILES)
def test_discrete_output(generated, snapshot, path):
    assert (generated / path).read_text(encoding="utf-8") == snapshot
