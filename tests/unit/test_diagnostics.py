import pytest

from gemseo_gantry.diagnostics import (
    SEMANTIC_CODES,
    STRUCTURAL_CODES,
    VALIDATION_WARNING_CODES,
    toml_path,
)


@pytest.mark.parametrize(
    ("parts", "expected"),
    [
        pytest.param(("variables", 2, "name"), "variables[2].name", id="index"),
        pytest.param(
            ("disciplines", "My Disc", "inputs", 0),
            'disciplines."My Disc".inputs[0]',
            id="quoted key",
        ),
        pytest.param(("scenarios", 'a"b'), r'scenarios."a\"b"', id="escaped quote"),
        pytest.param(("scenarios", "sub-1"), "scenarios.sub-1", id="bare dash"),
        pytest.param(
            ("scenarios", "a\tb\x01"), r'scenarios."a\tb\u0001"', id="control"
        ),
    ],
)
def test_toml_path(parts, expected):
    assert toml_path(*parts) == expected


def test_validation_code_groups_are_disjoint():
    assert not STRUCTURAL_CODES & SEMANTIC_CODES
    assert not (STRUCTURAL_CODES | SEMANTIC_CODES) & VALIDATION_WARNING_CODES
