from __future__ import annotations

from pathlib import Path
from tomllib import TOMLDecodeError

import pytest

from gemseo_gantry.diagnostics import Diagnostic, DiagnosticCode
from gemseo_gantry.model.data_model import FormulationType, ProblemDefinition
from gemseo_gantry.validation import (
    InvalidProblemError,
    ValidationResult,
    validate_toml,
)


def _write(tmp_path: Path, content: str) -> Path:
    p = tmp_path / "problem.toml"
    p.write_text(content)
    return p


# -- stage 1: syntax -----------------------------------------------------------


def test_toml_syntax_error_raises_decode_error(tmp_path):
    p = _write(tmp_path, "[disciplines\n")  # unclosed bracket
    with pytest.raises(TOMLDecodeError):
        validate_toml(p)


# -- stage 2: structural -------------------------------------------------------


def test_missing_required_variable_field_raises_value_error(tmp_path):
    p = _write(
        tmp_path,
        """
[disciplines.drag]
inputs = ["h"]
outputs = ["duty_cycle"]

[[variables]]
unit = "m"
# name missing
""",
    )
    with pytest.raises(ValueError, match="name"):
        validate_toml(p)


def test_extra_field_in_discipline_raises(tmp_path):
    p = _write(
        tmp_path,
        """
[disciplines.drag]
inputs = ["h"]
outputs = ["duty_cycle"]
unknown_key = "oops"
""",
    )
    with pytest.raises(ValueError, match="unknown_key"):
        validate_toml(p)


def test_extra_field_at_top_level_raises(tmp_path):
    p = _write(
        tmp_path,
        """
[disciplines.drag]
inputs = ["h"]
outputs = ["duty_cycle"]

[custom_section]
key = "value"
""",
    )
    with pytest.raises(ValueError, match="custom_section"):
        validate_toml(p)


def test_structural_error_without_location() -> None:
    from gemseo_gantry.validation.pipeline import _structural_diagnostics

    error = {"loc": (), "msg": "Value error, something bad", "type": "value_error"}
    diagnostics = _structural_diagnostics([error])  # type: ignore[list-item]
    assert diagnostics == [Diagnostic(DiagnosticCode.INVALID_VALUE, "something bad")]


_STRUCTURE_BASE = """
[disciplines.drag]
inputs = ["h"]
outputs = ["duty_cycle"]

[[variables]]
name = "h"
unit = "m"

[[variables]]
unit = "-"
{field}
"""


@pytest.mark.parametrize(
    ("field", "code", "loc"),
    [
        pytest.param("", DiagnosticCode.MISSING_FIELD, "variables[1].name"),
        pytest.param(
            "name = 'duty_cycle'\ndimension = 1\ncolour = 'red'",
            DiagnosticCode.UNKNOWN_FIELD,
            "variables[1].colour",
        ),
        pytest.param(
            "name = 'duty_cycle'\ndimension = 'one'",
            DiagnosticCode.WRONG_TYPE,
            "variables[1].dimension",
        ),
        pytest.param(
            "name = 'duty_cycle'\ndimension = 0",
            DiagnosticCode.INVALID_VALUE,
            "variables[1].dimension",
        ),
        pytest.param(
            "name = 'duty_cycle'\ndimension = 1.5",
            DiagnosticCode.WRONG_TYPE,
            "variables[1].dimension",
        ),
        pytest.param(
            "name = 'duty_cycle'\ndimension = 1\nlower_bound = 'abc'",
            DiagnosticCode.WRONG_TYPE,
            "variables[1].lower_bound",
            id="value fitting no member of a union",
        ),
        pytest.param(
            "name = 'duty_cycle'\ndimension = 2\ndefault_value = [1.0, 'a']",
            DiagnosticCode.WRONG_TYPE,
            "variables[1].default_value[1]",
            id="bad item in the list member of a union",
        ),
    ],
)
def test_structural_errors_carry_a_code_and_location(tmp_path, field, code, loc):
    p = _write(tmp_path, _STRUCTURE_BASE.format(field=field))
    with pytest.raises(InvalidProblemError) as excinfo:
        validate_toml(p)
    assert [(e.code, e.loc) for e in excinfo.value.errors] == [(code, loc)]


def test_every_structural_error_is_its_own_diagnostic(tmp_path):
    p = _write(
        tmp_path,
        """
[disciplines."My Drag"]
inputs = ["h"]
outputs = ["duty_cycle"]
unknown_key = "oops"

[[variables]]
name = "h"
dimension = 0

[[variables]]
unit = "-"
""",
    )
    with pytest.raises(InvalidProblemError) as excinfo:
        validate_toml(p)
    locs = [e.loc for e in excinfo.value.errors]
    assert 'disciplines."My Drag".unknown_key' in locs
    assert "variables[0].dimension" in locs
    assert "variables[1].name" in locs
    assert len(locs) == len(set(locs)) > 2


def test_structural_message_leaves_the_location_to_loc(tmp_path):
    p = _write(
        tmp_path,
        """
[disciplines.drag]
inputs = ["h"]
outputs = ["duty_cycle"]
unknown_key = "oops"
""",
    )
    with pytest.raises(InvalidProblemError) as exc_info:
        validate_toml(p)
    (error,) = [e for e in exc_info.value.errors if e.code == "unknown_field"]
    assert error.loc == "disciplines.drag.unknown_key"
    assert error.message == "Extra inputs are not permitted"
    # The exception's own message still says where, for Python callers.
    assert "disciplines.drag.unknown_key: Extra inputs" in str(exc_info.value)


def test_extra_field_in_variable_raises(tmp_path):
    p = _write(
        tmp_path,
        """
[disciplines.drag]
inputs = ["h"]
outputs = ["duty_cycle"]

[[variables]]
name = "h"
unit = "m"
data_type = "real"
dimension = 1
unknown_key = "oops"
""",
    )
    with pytest.raises(ValueError, match="unknown_key"):
        validate_toml(p)


def test_extra_field_in_objective_raises(tmp_path):
    p = _write(
        tmp_path,
        """
[disciplines.drag]
inputs = ["x"]
outputs = ["y"]

[scenarios.s1]
design_variables = ["x"]
disciplines = ["drag"]

[[scenarios.s1.objectives]]
variable = "y"
unknown_key = "oops"
""",
    )
    with pytest.raises(ValueError, match="unknown_key"):
        validate_toml(p)


def test_extra_field_in_constraint_raises(tmp_path):
    p = _write(
        tmp_path,
        """
[disciplines.drag]
inputs = ["x"]
outputs = ["y"]

[scenarios.s1]
design_variables = ["x"]
disciplines = ["drag"]

[[scenarios.s1.objectives]]
variable = "y"

[[scenarios.s1.constraints]]
variable = "y"
unknown_key = "oops"
""",
    )
    with pytest.raises(ValueError, match="unknown_key"):
        validate_toml(p)


def test_extra_field_in_scenario_raises(tmp_path):
    p = _write(
        tmp_path,
        """
[disciplines.drag]
inputs = ["x"]
outputs = ["y"]

[scenarios.s1]
design_variables = ["x"]
disciplines = ["drag"]
unknown_key = "oops"

[[scenarios.s1.objectives]]
variable = "y"
""",
    )
    with pytest.raises(ValueError, match="unknown_key"):
        validate_toml(p)


def test_structural_error_stops_pipeline_before_semantic(tmp_path):
    """Stage 2 failure must not allow Stage 3 to run."""
    p = _write(
        tmp_path,
        """
[disciplines.drag]
inputs = ["x"]
outputs = ["y"]

[[variables]]
name = "x"
unit = "m"
data_type = "real"
dimension = 1

[scenarios.s1]
design_variables = ["x"]
disciplines = ["drag"]
bogus_key = "oops"

[[scenarios.s1.objectives]]
variable = "y"
""",
    )
    with pytest.raises(ValueError, match="bogus_key") as exc_info:
        validate_toml(p)
    # Must be a structural error message, not a semantic one about 'y' missing from variables
    assert "semantic" not in str(exc_info.value).lower()


# -- stage 3: semantic ---------------------------------------------------------


def test_semantic_error_raises_value_error(tmp_path):
    p = _write(
        tmp_path,
        """
[disciplines.drag]
inputs = ["h"]
outputs = ["duty_cycle"]

[disciplines.power]
inputs = ["h"]
outputs = ["duty_cycle"]

[[variables]]
name = "h"
unit = "m"
data_type = "real"
dimension = 1
default_value = 1.0

[[variables]]
name = "duty_cycle"
unit = "-"
data_type = "real"
dimension = 1
""",
    )
    with pytest.raises(ValueError, match="duty_cycle"):
        validate_toml(p)


def test_all_semantic_violations_reported_together(tmp_path):
    p = _write(
        tmp_path,
        """
[disciplines.drag]
inputs = ["h"]
outputs = ["duty_cycle"]

[disciplines.power]
inputs = ["h"]
outputs = ["duty_cycle"]

[scenarios.vleo]
design_variables = ["h"]
disciplines = ["drag", "power", "ghost"]

[[scenarios.vleo.objectives]]
variable = "duty_cycle"

[[variables]]
name = "h"
unit = "m"
data_type = "real"
dimension = 1
default_value = 1.0

[[variables]]
name = "duty_cycle"
unit = "-"
data_type = "real"
dimension = 1
""",
    )
    with pytest.raises(ValueError, match="duty_cycle") as exc_info:
        validate_toml(p)
    msg = str(exc_info.value)
    assert "duty_cycle" in msg  # double-output
    assert "ghost" in msg  # missing discipline


def test_no_disciplines_raises_value_error(tmp_path):
    p = _write(tmp_path, "[disciplines]\n")  # present but empty
    with pytest.raises(
        ValueError, match="disciplines: Dictionary should have at least 1 item"
    ):
        validate_toml(p)


# -- happy path ----------------------------------------------------------------


def test_valid_toml_returns_validation_result(tmp_path):
    p = _write(
        tmp_path,
        """
[disciplines.drag]
inputs = ["h"]
outputs = ["duty_cycle"]

[[variables]]
name = "h"
unit = "m"
data_type = "real"
dimension = 1

[[variables]]
name = "duty_cycle"
unit = "-"
data_type = "real"
dimension = 1
""",
    )
    result = validate_toml(p)
    assert isinstance(result, ValidationResult)
    assert isinstance(result.problem, ProblemDefinition)
    assert result.warnings == []
    assert len(result.problem.disciplines) == 1
    assert result.problem.disciplines[0].name == "Drag"


def test_valid_toml_no_warnings_on_clean_input(tmp_path):
    """A clean TOML with no issues returns an empty warnings list."""
    p = _write(
        tmp_path,
        """
[disciplines.drag]
inputs = ["h"]
outputs = ["duty_cycle"]

[[variables]]
name = "h"
unit = "m"
data_type = "real"
dimension = 1

[[variables]]
name = "duty_cycle"
unit = "-"
data_type = "real"
dimension = 1
""",
    )
    result = validate_toml(p)
    assert isinstance(result, ValidationResult)
    assert result.warnings == []


def test_file_not_found_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        validate_toml(tmp_path / "ghost.toml")


_ONE_DISCIPLINE = """
[disciplines.drag]
inputs = ["h"]
outputs = ["duty_cycle"]

[[variables]]
name = "h"
unit = "m"
data_type = "real"
dimension = 1
lower_bound = {lower}
upper_bound = 1.0
default_value = {default}

[[variables]]
name = "duty_cycle"
unit = "-"
data_type = "real"
dimension = 1
{extra}
"""


def test_gemseo_stage_errors_raise(tmp_path):
    p = _write(tmp_path, _ONE_DISCIPLINE.format(lower=2.0, default=1.5, extra=""))
    with pytest.raises(InvalidProblemError, match="Variable 'h'"):
        validate_toml(p)


def test_gemseo_stage_is_skipped_after_semantic_errors(tmp_path):
    duplicate = """
[[variables]]
name = "duty_cycle"
unit = "-"
data_type = "real"
dimension = 1
"""
    p = _write(
        tmp_path, _ONE_DISCIPLINE.format(lower=2.0, default=1.5, extra=duplicate)
    )
    with pytest.raises(InvalidProblemError) as excinfo:
        validate_toml(p)
    assert "duty_cycle" in str(excinfo.value)
    assert "Variable 'h'" not in str(excinfo.value)


TOML = """
[disciplines.disc_a]
inputs = ["x"]
outputs = ["sub_obj"]

[disciplines.disc_b]
inputs = ["x", "w"]
outputs = ["obj"]

[scenarios.sub]
design_variables = ["x"]
disciplines = ["disc_a"]
objectives = [{ variable = "sub_obj" }]

[scenarios.root]
design_variables = ["w"]
disciplines = ["disc_b", "Sub"]
formulation = "BiLevel"
objectives = [{ variable = "obj" }]

[[variables]]
name = "x"
data_type = "real"
dimension = 1
lower_bound = 0.0
upper_bound = 1.0
default_value = 0.5

[[variables]]
name = "w"
data_type = "real"
dimension = 1
lower_bound = 0.0
upper_bound = 1.0
default_value = 0.5

[[variables]]
name = "sub_obj"
data_type = "real"
dimension = 1

[[variables]]
name = "obj"
data_type = "real"
dimension = 1
"""


def test_formulation_is_parsed(tmp_path: Path):
    toml = tmp_path / "p.toml"
    toml.write_text(TOML)
    result = validate_toml(toml)
    by_name = {s.name: s for s in result.problem.scenarios}
    assert by_name["Root"].formulation == FormulationType.BILEVEL
    assert by_name["Sub"].formulation is None


def test_valid_toml_with_warning_returns_non_empty_warnings(tmp_path):
    """A discipline with no outputs produces a warning, not an error (pipeline-level)."""
    p = tmp_path / "problem.toml"
    p.write_text(
        '[disciplines.drag]\ninputs = ["h"]\noutputs = ["duty_cycle"]\n'
        '[disciplines.sink]\ninputs = ["duty_cycle"]\noutputs = []\n\n'
        '[[variables]]\nname = "h"\nunit = "m"\ndata_type = "real"\ndimension = 1\n\n'
        '[[variables]]\nname = "duty_cycle"\nunit = "-"\ndata_type = "real"\ndimension = 1\n'
    )
    from gemseo_gantry.validation import ValidationResult, validate_toml

    result = validate_toml(p)
    assert isinstance(result, ValidationResult)
    assert result.problem is not None
    assert any("sink" in w.message for w in result.warnings)


_FIXTURES_DIR = Path(__file__).parents[2] / "fixtures"


@pytest.mark.parametrize(
    "toml_path", sorted(_FIXTURES_DIR.glob("*.toml")), ids=lambda path: path.stem
)
def test_every_fixture_validates(toml_path: Path):
    """Shared fixtures stay valid, so tests over them cover problems users can build."""
    validate_toml(toml_path)
