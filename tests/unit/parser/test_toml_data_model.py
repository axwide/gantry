import pytest
from pydantic import ValidationError

from gemseo_gantry.model.data_model import DataType, Variable
from gemseo_gantry.parser.toml_data_model import TomlScenario, TomlVariable
from gemseo_gantry.parser.toml_parser import parse_toml


def test_toml_variable_unit_defaults_to_none():
    v = TomlVariable(name="x", data_type="real", dimension=1)
    assert v.unit is None


def test_toml_variable_unit_accepts_string():
    v = TomlVariable(name="x", unit="km", data_type="real", dimension=1)
    assert v.unit == "km"


def test_toml_variable_unit_accepts_empty_string():
    v = TomlVariable(name="x", unit="", data_type="real", dimension=1)
    assert v.unit == ""


def test_variable_unit_defaults_to_none():
    v = Variable(name="x", data_type="real", dimension=1)
    assert v.unit is None


def test_variable_unit_accepts_string():
    v = Variable(name="x", unit="km", data_type="real", dimension=1)
    assert v.unit == "km"


def test_toml_variable_defaults_to_a_real_scalar():
    v = TomlVariable(name="x")
    assert v.data_type is DataType.REAL
    assert v.dimension == 1


def test_toml_variable_rejects_the_old_float_type():
    with pytest.raises(ValidationError):
        TomlVariable(name="x", data_type="float")  # pyright: ignore[reportArgumentType]


def test_parse_toml_fills_in_variable_defaults(tmp_path):
    toml = tmp_path / "problem.toml"
    toml.write_text(
        '[disciplines.d]\ninputs = ["x"]\noutputs = ["y"]\n\n'
        '[[variables]]\nname = "x"\n\n'
        '[[variables]]\nname = "y"\ndata_type = "integer"\ndimension = 3\n'
    )
    variables = {v.name: v for v in parse_toml(toml).variables}
    assert (variables["x"].data_type, variables["x"].dimension) == (DataType.REAL, 1)
    assert (variables["y"].data_type, variables["y"].dimension) == (
        DataType.INTEGER,
        3,
    )


def test_scenario_needs_an_objective():
    with pytest.raises(ValidationError):
        TomlScenario(design_variables=["x"], disciplines=["d"], objectives=[])
