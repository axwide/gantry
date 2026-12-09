"""Run the validation stages in order.

The stages are TOML syntax, structure, gantry's semantic checks, then the
checks GEMSEO makes when the problem is built from placeholder disciplines.
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path
from types import UnionType
from typing import Any, Union, get_args, get_origin

from pydantic import BaseModel, ValidationError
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
            errors: The errors, whose locations and messages make up the
                exception's message.
            warnings: The warnings found in the same pass.
        """
        super().__init__(
            "\n".join(f"{e.loc}: {e.message}" if e.loc else e.message for e in errors)
        )
        self.errors = errors
        self.warnings = warnings or []


def _structural_code(error_type: str) -> DiagnosticCode:
    """Return gantry's code for a pydantic error type."""
    if error_type == "missing":
        return DiagnosticCode.MISSING_FIELD
    if error_type == "extra_forbidden":
        return DiagnosticCode.UNKNOWN_FIELD
    # Pydantic names its type errors `<type>_type`, or `<type>_parsing` when a
    # value of another type can't be converted. A float where an integer goes is
    # the same kind of mistake.
    if error_type.endswith(("_type", "_parsing")) or error_type == "int_from_float":
        return DiagnosticCode.WRONG_TYPE
    return DiagnosticCode.INVALID_VALUE


def _union_members(annotation: Any) -> tuple[Any, ...]:
    """Return the non-None members of a union, or the annotation alone."""
    if get_origin(annotation) in (Union, UnionType):
        return tuple(a for a in get_args(annotation) if a is not type(None))
    return (annotation,)


def _strip_union_tags(
    loc: tuple[str | int, ...],
) -> tuple[tuple[str | int, ...], int | None]:
    """Drop the union member tags pydantic adds to an error's location.

    Pydantic validates a value against each member of a union, such as
    ``float | list[float]``, and tags the location with the member it tried
    (``lower_bound.float``). Those tags aren't TOML keys.

    Returns:
        The location without tags, and the length of the union field's own
        location if the error went through a union.
    """
    annotation: Any = TomlProblemDefinition
    kept: list[str | int] = []
    union_at: int | None = None
    for part in loc:
        first, *others = _union_members(annotation)
        if others:
            union_at = len(kept)
            # Past the tag, gantry's schema only nests plain lists of scalars.
            annotation = None
            continue
        annotation = first
        kept.append(part)
        if isinstance(annotation, type) and issubclass(annotation, BaseModel):
            field = annotation.model_fields.get(str(part))
            annotation = field.annotation if field else None
        elif get_origin(annotation) is dict:
            annotation = get_args(annotation)[1]
        elif get_origin(annotation) is list:
            annotation = get_args(annotation)[0]
        else:
            annotation = None
    return tuple(kept), union_at


def _join_alternatives(messages: list[str]) -> str:
    """Join the messages of a union's members into one sentence."""
    prefix = "Input should be "
    if len(messages) > 1 and all(m.startswith(prefix) for m in messages):
        return prefix + " or ".join(m.removeprefix(prefix) for m in messages)
    return " or ".join(messages)


def _structural_diagnostics(errors: list[ErrorDetails]) -> list[Diagnostic]:
    """Turn pydantic's errors into one diagnostic per offending TOML value.

    A value that fits no member of a union fails once per member. Only the
    errors that got furthest into the value are kept, since they're the closest
    to what the user meant (a bad item in a list, rather than "not a number"),
    and errors left at the same location are merged into one.
    """
    located = [(*_strip_union_tags(tuple(e.get("loc", ()))), e) for e in errors]
    deepest: dict[tuple[str | int, ...], int] = {}
    for loc, union_at, _ in located:
        if union_at is not None:
            key = loc[:union_at]
            deepest[key] = max(deepest.get(key, 0), len(loc))
    merged: dict[tuple[str | int, ...], tuple[set[DiagnosticCode], list[str]]] = {}
    for loc, union_at, error in located:
        if union_at is not None and len(loc) < deepest[loc[:union_at]]:
            continue
        codes, messages = merged.setdefault(loc, (set(), []))
        codes.add(_structural_code(error["type"]))
        msg = error["msg"].removeprefix("Value error, ")
        if msg not in messages:
            messages.append(msg)
    diagnostics = []
    for loc, (codes, messages) in merged.items():
        msg = _join_alternatives(messages)
        code = codes.pop() if len(codes) == 1 else DiagnosticCode.WRONG_TYPE
        # The message leaves the location to `loc`, which every renderer shows.
        diagnostics.append(Diagnostic(code, msg, loc=toml_path(*loc) if loc else None))
    return diagnostics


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
        errors = _structural_diagnostics(exc.errors(include_url=False))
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
