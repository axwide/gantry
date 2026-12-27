"""What gantry generates for a scenario without an objective."""

from pathlib import Path

import pytest

_TOML_PATH = Path(__file__).parents[2] / "fixtures" / "sampling_only.toml"

# The files that differ from those of an optimized scenario. The design space
# has no default values, which only an optimization needs.
_FILES = [
    "out/lib/design_space.py",
    "out/lib/wing_sweep.py",
    "execute_wing_sweep.py",
    "postprocess_wing_sweep.py",
]


@pytest.fixture(scope="module")
def generated(tmp_path_factory):
    from gemseo_gantry.generator.lib_generator import generate_lib
    from gemseo_gantry.generator.scaffold_generator import generate_scaffold
    from gemseo_gantry.parser.toml_parser import parse_toml

    root = tmp_path_factory.mktemp("sampling_only")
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
def test_sampling_only_output(generated, snapshot, path):
    assert (generated / path).read_text(encoding="utf-8") == snapshot
