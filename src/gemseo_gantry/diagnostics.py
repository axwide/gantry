"""Errors and warnings with a stable code, shared by validation and the CLI.

``--json`` consumers, such as agents, branch on a diagnostic's code instead of
parsing its message, and use its ``loc`` to find the TOML entry it is about.
"""

from __future__ import annotations

import re
from enum import StrEnum

import pydantic
from pydantic import ConfigDict


class DiagnosticCode(StrEnum):
    """Stable, machine-readable identity of a diagnostic.

    Codes are part of the CLI's output contract: rename one only as a breaking
    change, and list every code in ``docs/cli.md``.
    """

    # The TOML argument
    NOT_A_TOML_FILE = "not_a_toml_file"
    NO_TOML_FOUND = "no_toml_found"
    AMBIGUOUS_TOML = "ambiguous_toml"
    TOML_NOT_FOUND = "toml_not_found"
    TOML_SYNTAX = "toml_syntax"
    # Structure: the TOML doesn't match the problem-definition schema
    MISSING_FIELD = "missing_field"
    UNKNOWN_FIELD = "unknown_field"
    WRONG_TYPE = "wrong_type"
    INVALID_VALUE = "invalid_value"
    # Semantics: gantry's own checks across TOML entries
    UNGENERATABLE_NAME = "ungeneratable_name"
    RESERVED_NAME = "reserved_name"
    DUPLICATE_VARIABLE = "duplicate_variable"
    DUPLICATE_OUTPUT = "duplicate_output"
    UNKNOWN_VARIABLE = "unknown_variable"
    UNKNOWN_DISCIPLINE = "unknown_discipline"
    DESIGN_VARIABLE_WITHOUT_DEFAULT = "design_variable_without_default"
    NAME_COLLISION = "name_collision"
    MODULE_NAME_COLLISION = "module_name_collision"
    EXECUTOR_NAME_COLLISION = "executor_name_collision"
    FORMULATION_MISMATCH = "formulation_mismatch"
    NO_ROOT_SCENARIO = "no_root_scenario"
    MULTI_OBJECTIVE_SUB_SCENARIO = "multi_objective_sub_scenario"
    SUB_SCENARIO_WITHOUT_OBJECTIVE = "sub_scenario_without_objective"
    CONSTRAINT_WITHOUT_OBJECTIVE = "constraint_without_objective"
    NO_OBJECTIVE_OR_OBSERVABLE = "no_objective_or_observable"
    UNUSED_VARIABLE = "unused_variable"
    DISCIPLINE_WITHOUT_INPUTS = "discipline_without_inputs"
    DESIGN_VARIABLE_IS_OUTPUT = "design_variable_is_output"
    INVALID_VARIABLE_SETTINGS = "invalid_variable_settings"
    CATEGORICAL_NOT_ALLOWED = "categorical_not_allowed"
    CATEGORICAL_MULTI_OBJECTIVE = "categorical_multi_objective"
    # Semantics: what GEMSEO rejects when it builds the problem
    REJECTED_VARIABLE = "rejected_variable"
    REJECTED_SCENARIO = "rejected_scenario"
    REJECTED_OBJECTIVE = "rejected_objective"
    REJECTED_CONSTRAINT = "rejected_constraint"
    REJECTED_OBSERVABLE = "rejected_observable"
    EMPTY_DESIGN_SPACE = "empty_design_space"
    # A valid problem that uses a feature gantry doesn't support yet
    UNSUPPORTED = "unsupported"
    # Validation warnings
    DISCIPLINE_WITHOUT_OUTPUTS = "discipline_without_outputs"
    EQUAL_BOUNDS = "equal_bounds"
    UNBOUNDED_DOE_VARIABLE = "unbounded_doe_variable"
    DROPPED_DESIGN_VARIABLE = "dropped_design_variable"
    NO_OBJECTIVE = "no_objective"
    # Command options and output targets
    INVALID_LIB_NAME = "invalid_lib_name"
    TARGET_EXISTS = "target_exists"
    LIB_NOT_FOUND = "lib_not_found"
    SCAFFOLD_PATH_CONFLICT = "scaffold_path_conflict"
    IMPORT_PATH = "import_path"
    N2_TOO_FEW_DISCIPLINES = "n2_too_few_disciplines"
    XDSM_NO_SCENARIOS = "xdsm_no_scenarios"
    # Anything unexpected
    INTERNAL = "internal"


STRUCTURAL_CODES = frozenset(
    {
        DiagnosticCode.MISSING_FIELD,
        DiagnosticCode.UNKNOWN_FIELD,
        DiagnosticCode.WRONG_TYPE,
        DiagnosticCode.INVALID_VALUE,
    }
)
"""The codes of errors in the TOML's structure."""

SEMANTIC_CODES = frozenset(
    {
        DiagnosticCode.UNGENERATABLE_NAME,
        DiagnosticCode.RESERVED_NAME,
        DiagnosticCode.DUPLICATE_VARIABLE,
        DiagnosticCode.DUPLICATE_OUTPUT,
        DiagnosticCode.UNKNOWN_VARIABLE,
        DiagnosticCode.UNKNOWN_DISCIPLINE,
        DiagnosticCode.DESIGN_VARIABLE_WITHOUT_DEFAULT,
        DiagnosticCode.NAME_COLLISION,
        DiagnosticCode.MODULE_NAME_COLLISION,
        DiagnosticCode.EXECUTOR_NAME_COLLISION,
        DiagnosticCode.FORMULATION_MISMATCH,
        DiagnosticCode.NO_ROOT_SCENARIO,
        DiagnosticCode.MULTI_OBJECTIVE_SUB_SCENARIO,
        DiagnosticCode.SUB_SCENARIO_WITHOUT_OBJECTIVE,
        DiagnosticCode.CONSTRAINT_WITHOUT_OBJECTIVE,
        DiagnosticCode.NO_OBJECTIVE_OR_OBSERVABLE,
        DiagnosticCode.UNUSED_VARIABLE,
        DiagnosticCode.DISCIPLINE_WITHOUT_INPUTS,
        DiagnosticCode.DESIGN_VARIABLE_IS_OUTPUT,
        DiagnosticCode.INVALID_VARIABLE_SETTINGS,
        DiagnosticCode.CATEGORICAL_NOT_ALLOWED,
        DiagnosticCode.CATEGORICAL_MULTI_OBJECTIVE,
        DiagnosticCode.REJECTED_VARIABLE,
        DiagnosticCode.REJECTED_SCENARIO,
        DiagnosticCode.REJECTED_OBJECTIVE,
        DiagnosticCode.REJECTED_CONSTRAINT,
        DiagnosticCode.REJECTED_OBSERVABLE,
        DiagnosticCode.EMPTY_DESIGN_SPACE,
    }
)
"""The codes of errors in the problem's consistency, gantry's or GEMSEO's."""

VALIDATION_WARNING_CODES = frozenset(
    {
        DiagnosticCode.DISCIPLINE_WITHOUT_OUTPUTS,
        DiagnosticCode.EQUAL_BOUNDS,
        DiagnosticCode.UNBOUNDED_DOE_VARIABLE,
        DiagnosticCode.DROPPED_DESIGN_VARIABLE,
        DiagnosticCode.NO_OBJECTIVE,
    }
)
"""The codes of the warnings validation reports."""


@pydantic.dataclasses.dataclass(config=ConfigDict(extra="forbid"))
class Diagnostic:
    """One error or warning.

    Attributes:
        code: The stable identity of the diagnostic.
        message: The human-readable explanation, complete on its own.
        loc: The TOML key path the diagnostic is about, such as
            ``scenarios.sellar.constraints[0].variable``, if one entry applies.
    """

    code: DiagnosticCode
    message: str
    loc: str | None = None


_BARE_KEY = re.compile(r"[A-Za-z0-9_-]+")


def toml_path(*parts: str | int) -> str:
    """Join keys and array indices into a TOML key path.

    Keys that aren't TOML bare keys are quoted, as TOML itself would write them.

    Args:
        *parts: The keys and array indices, outermost first.

    Returns:
        The path, e.g. ``disciplines."My Disc".inputs[0]``.
    """
    path = ""
    for part in parts:
        if isinstance(part, int):
            path += f"[{part}]"
            continue
        key = part if _BARE_KEY.fullmatch(part) else f'"{_escape(part)}"'
        path += f".{key}" if path else key
    return path


# Escapes of a TOML basic string, other than the \uXXXX form used below.
_ESCAPES = {
    "\\": "\\\\",
    '"': '\\"',
    "\b": "\\b",
    "\t": "\\t",
    "\n": "\\n",
    "\f": "\\f",
    "\r": "\\r",
}


def _escape(key: str) -> str:
    """Escape a key as the content of a TOML basic string."""
    return "".join(
        _ESCAPES.get(c)
        or (f"\\u{ord(c):04X}" if ord(c) < 0x20 or ord(c) == 0x7F else c)
        for c in key
    )
