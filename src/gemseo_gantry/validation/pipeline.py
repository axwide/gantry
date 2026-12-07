"""Run the validation stages in order.

The stages are TOML syntax, structure, gantry's semantic checks, then the
checks GEMSEO makes when the problem is built from placeholder disciplines.
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path

from pydantic import ValidationError
from pydantic_core import ErrorDetails

from .. import validation
from ..diagnostics import Diagnostic, DiagnosticCode, toml_path
from ..model.data_model import ProblemDefinition
from ..parser.toml_data_model import TomlProblemDefinition
from ..parser.toml_parser import build_problem_definition
from . import semantic


@dataclass
class ValidationResult:
    """The outcome of a validation that passed.

    Attributes:
        problem: The validated problem, in the internal model.
        warnings: Semantic warnings that don't block generation.
    """

    problem: ProblemDefinition
    warnings: list[Diagnostic]


class InvalidProblemError(ValueError):
    """Raised when the problem's structure or semantics are invalid.

    Carries one diagnostic per error, and the warnings gathered in the same pass
    so callers can still surface them alongside the errors.
    """

    def __init__(
        self, errors: list[Diagnostic], warnings: list[Diagnostic] | None = None
    ) -> None:
        """Initialize the error.

        Args:
            errors: The errors, whose messages make up the exception's message.
            warnings: The warnings found in the same pass.
        """
        super().__init__("\n".join(e.message for e in errors))
        self.errors = errors
        self.warnings = warnings or []


def _structural_code(error_type: str) -> DiagnosticCode:
    """Return gantry's code for a pydantic error type."""
    if error_type == "missing":
        return DiagnosticCode.MISSING_FIELD
    if error_type == "extra_forbidden":
        return DiagnosticCode.UNKNOWN_FIELD
    # Pydantic names its type errors `<type>_type`, or `<type>_parsing` when a
    # value of another type can't be converted.
    if error_type.endswith(("_type", "_parsing")):
        return DiagnosticCode.WRONG_TYPE
    return DiagnosticCode.INVALID_VALUE


def _structural_diagnostic(error: ErrorDetails) -> Diagnostic:
    loc = error.get("loc", ())
    msg = error["msg"].removeprefix("Value error, ")
    return Diagnostic(
        _structural_code(error["type"]),
        f"{' -> '.join(str(p) for p in loc)}: {msg}" if loc else msg,
        loc=toml_path(*loc) if loc else None,
    )


def validate_toml(path: Path) -> ValidationResult:
    """Validate a problem-definition TOML and build its problem model.

    Args:
        path: The TOML file.

    Returns:
        The problem model and any semantic warnings.

    Raises:
        tomllib.TOMLDecodeError: If the file isn't valid TOML.
        InvalidProblemError: If the structure doesn't match the schema, or a
            semantic check fails.
        NotImplementedError: If the problem uses a feature gantry doesn't support yet.
    """
    with path.open("rb") as f:
        raw = tomllib.load(f)

    try:
        parsed = TomlProblemDefinition.model_validate(raw)
    except ValidationError as exc:
        errors = [_structural_diagnostic(e) for e in exc.errors(include_url=False)]
        raise InvalidProblemError(errors) from exc

    errors, warnings = semantic.run_all(parsed)
    # The GEMSEO build needs every reference to resolve, so it only runs on a
    # problem that passed gantry's own checks.
    if not errors:
        gemseo_errors, gemseo_warnings = validation.gemseo_checks.run_all(parsed)
        errors.extend(gemseo_errors)
        warnings.extend(gemseo_warnings)
    if errors:
        raise InvalidProblemError(errors, warnings)

    return ValidationResult(
        problem=build_problem_definition(parsed),
        warnings=warnings,
    )
