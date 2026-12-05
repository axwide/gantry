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
    warnings: list[str]


class SemanticValidationError(ValueError):
    """Raised when semantic checks fail.

    Carries the warnings gathered in the same pass so callers can still surface
    them alongside the errors instead of discarding them.
    """

    def __init__(self, errors: list[str], warnings: list[str]) -> None:
        """Initialize the error.

        Args:
            errors: The semantic errors, joined into the message.
            warnings: The warnings found in the same pass.
        """
        super().__init__("\n".join(errors))
        self.warnings = warnings


def _fmt_pydantic_error(error: ErrorDetails) -> str:
    loc = error.get("loc", ())
    msg = error["msg"].removeprefix("Value error, ")
    if loc:
        loc_str = " -> ".join(str(p) for p in loc)
        return f"{loc_str}: {msg}"
    return msg


def validate_toml(path: Path) -> ValidationResult:
    """Validate a problem-definition TOML and build its problem model.

    Args:
        path: The TOML file.

    Returns:
        The problem model and any semantic warnings.

    Raises:
        tomllib.TOMLDecodeError: If the file isn't valid TOML.
        ValueError: If the structure doesn't match the schema.
        SemanticValidationError: If a semantic check fails.
        NotImplementedError: If the problem uses a feature gantry doesn't support yet.
    """
    with path.open("rb") as f:
        raw = tomllib.load(f)

    try:
        parsed = TomlProblemDefinition.model_validate(raw)
    except ValidationError as exc:
        messages = [_fmt_pydantic_error(e) for e in exc.errors(include_url=False)]
        raise ValueError("\n".join(messages)) from exc

    errors, warnings = semantic.run_all(parsed)
    # The GEMSEO build needs every reference to resolve, so it only runs on a
    # problem that passed gantry's own checks.
    if not errors:
        gemseo_errors, gemseo_warnings = validation.gemseo_checks.run_all(parsed)
        errors.extend(gemseo_errors)
        warnings.extend(gemseo_warnings)
    if errors:
        raise SemanticValidationError(errors, warnings)

    return ValidationResult(
        problem=build_problem_definition(parsed),
        warnings=warnings,
    )
