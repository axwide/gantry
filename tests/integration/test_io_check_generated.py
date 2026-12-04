"""check_discipline_io on disciplines built from generated code, as a user would."""

import importlib
import importlib.util
import sys
from pathlib import Path

import pytest

from gemseo_gantry.io_check import IOMismatchError, check_discipline_io

FIXTURES = Path(__file__).parent.parent / "fixtures"
LIB = "io_check_lib"


@pytest.fixture(scope="module")
def sellar_lib(tmp_path_factory):
    from gemseo_gantry import generate_lib
    from gemseo_gantry.parser.toml_parser import parse_toml

    root = tmp_path_factory.mktemp("sellar")
    generate_lib(parse_toml(FIXTURES / "sellar.toml"), root, LIB, is_import_root=True)
    sys.path.insert(0, str(root))
    try:
        yield
    finally:
        sys.path.remove(str(root))
        for name in [n for n in sys.modules if n == LIB or n.startswith(f"{LIB}.")]:
            del sys.modules[name]


@pytest.fixture(scope="module")
def physics():
    path = FIXTURES / "solved" / "sellar" / "physics.py"
    spec = importlib.util.spec_from_file_location("sellar_physics", path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _discipline(name, compute):
    """Subclass the generated base the way a filled-in scaffold does."""
    base = getattr(importlib.import_module(f"{LIB}.{name}_base"), f"{name}Base")
    inputs = getattr(importlib.import_module(f"{LIB}.{name}_io"), f"{name}Inputs")

    class Filled(base):
        def _run(self, input_data):
            return compute(inputs.from_dict(input_data))

    return Filled()


@pytest.mark.usefixtures("sellar_lib")
@pytest.mark.parametrize("name", ["Sellar1", "Sellar2", "SellarSystem"])
def test_real_sellar_physics_matches_the_toml(name, physics):
    assert check_discipline_io(_discipline(name, physics.COMPUTE[name])).ok


@pytest.mark.usefixtures("sellar_lib")
def test_a_forgotten_input_and_a_typoed_output_are_caught():
    def sellar_1(inputs):
        # Forgets y_2 and misspells y_1.
        return {"y1": (inputs.z[0] ** 2 + inputs.z[1] + inputs.x_1) ** 0.5}

    with pytest.raises(IOMismatchError) as info:
        check_discipline_io(_discipline("Sellar1", sellar_1))

    report = info.value.report
    assert report.unused_inputs == ("y_2",)
    assert report.missing_outputs == ("y_1",)
    assert report.undeclared_outputs == ("y1",)
