"""What gantry generates for categorical variables."""

from pathlib import Path

import pytest

_TOML_PATH = Path(__file__).parents[2] / "fixtures" / "categorical.toml"

# The files that change with a categorical variable: one discipline takes a
# categorical design variable and outputs a categorical coupling.
_FILES = [
    "out/lib/design_space.py",
    "out/lib/material_selector_grammar.py",
    "out/lib/material_selector_io.py",
    "disciplines/material_selector.py",
    "execute_plate.py",
    "postprocess_plate.py",
]


@pytest.fixture(scope="module")
def generated(tmp_path_factory):
    from gemseo_gantry.generator.lib_generator import generate_lib
    from gemseo_gantry.generator.scaffold_generator import generate_scaffold
    from gemseo_gantry.parser.toml_parser import parse_toml

    root = tmp_path_factory.mktemp("categorical")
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
def test_categorical_output(generated, snapshot, path):
    assert (generated / path).read_text(encoding="utf-8") == snapshot
