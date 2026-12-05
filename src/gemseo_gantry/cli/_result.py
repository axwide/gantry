from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from typing import TYPE_CHECKING

import pydantic
from pydantic import BaseModel, ConfigDict, computed_field

from gemseo_gantry.artifacts import ArtifactKind, ArtifactStatus

if TYPE_CHECKING:  # pragma: no cover
    from ..model.data_model import ProblemDefinition


class DiagnosticCode(StrEnum):
    """Stable, machine-readable identity of a diagnostic.

    ``--json`` consumers, such as agents, branch on the code instead of parsing
    the message. Codes are part of the CLI's output contract: rename one only as
    a breaking change.
    """

    # The TOML argument
    NOT_A_TOML_FILE = "not_a_toml_file"
    NO_TOML_FOUND = "no_toml_found"
    AMBIGUOUS_TOML = "ambiguous_toml"
    TOML_NOT_FOUND = "toml_not_found"
    # Validation. Per-error codes are tracked in axwide/gantry-internal#66.
    TOML_SYNTAX = "toml_syntax"
    TOML_STRUCTURE = "toml_structure"
    TOML_SEMANTIC = "toml_semantic"
    VALIDATION_WARNING = "validation_warning"
    # Command options and output targets
    INVALID_LIB_NAME = "invalid_lib_name"
    TARGET_EXISTS = "target_exists"
    UNKNOWN_ARTIFACT = "unknown_artifact"
    RUNNABLE_WITHOUT_DISCIPLINES = "runnable_without_disciplines"
    LIB_NOT_FOUND = "lib_not_found"
    SCAFFOLD_PATH_CONFLICT = "scaffold_path_conflict"
    N2_TOO_FEW_DISCIPLINES = "n2_too_few_disciplines"
    XDSM_NO_SCENARIOS = "xdsm_no_scenarios"
    # Anything unexpected
    INTERNAL = "internal"


_C = DiagnosticCode
DIAGNOSTIC_TYPES: dict[DiagnosticCode, str] = {
    _C.NOT_A_TOML_FILE: "usage",
    _C.NO_TOML_FOUND: "usage",
    _C.AMBIGUOUS_TOML: "usage",
    _C.TOML_NOT_FOUND: "file_not_found",
    _C.TOML_SYNTAX: "syntax",
    _C.TOML_STRUCTURE: "structural",
    _C.TOML_SEMANTIC: "semantic",
    _C.VALIDATION_WARNING: "validation",
    _C.INVALID_LIB_NAME: "usage",
    _C.TARGET_EXISTS: "usage",
    _C.UNKNOWN_ARTIFACT: "usage",
    _C.RUNNABLE_WITHOUT_DISCIPLINES: "usage",
    _C.LIB_NOT_FOUND: "usage",
    _C.SCAFFOLD_PATH_CONFLICT: "usage",
    _C.N2_TOO_FEW_DISCIPLINES: "usage",
    _C.XDSM_NO_SCENARIOS: "usage",
    _C.INTERNAL: "internal",
}
"""The coarse category (``Diagnostic.type``) each code belongs to."""
del _C


@pydantic.dataclasses.dataclass(config=ConfigDict(extra="forbid"))
class Diagnostic:
    """One error or warning reported by a CLI command.

    Attributes:
        code: The stable identity of the diagnostic.
        message: The human-readable explanation.
        loc: Where in the input the diagnostic applies, if known.
    """

    code: DiagnosticCode
    message: str
    loc: str | None = None

    @computed_field
    @property
    def type(self) -> str:
        """The coarse category of :attr:`code`, e.g. ``"usage"`` or ``"semantic"``."""
        return DIAGNOSTIC_TYPES[self.code]


class CliFailure(Exception):
    """Raised by a command to fail with diagnostics.

    The command class catches it, reports it as a failed :class:`CliResult` (JSON
    or human, as the invocation asked) and exits with status 1.
    """

    def __init__(
        self,
        *errors: Diagnostic,
        warnings: Sequence[Diagnostic] = (),
        toml: str | None = None,
    ) -> None:
        """Initialize the failure.

        Args:
            *errors: The diagnostics that made the command fail.
            warnings: Warnings gathered before the failure, reported alongside.
            toml: The resolved TOML name to echo in the invocation, once known.
        """
        super().__init__("; ".join(e.message for e in errors))
        self.errors = list(errors)
        self.warnings = list(warnings)
        self.toml = toml


class Command(StrEnum):
    INIT = "init"
    VALIDATE = "validate"
    BUILD = "build"
    SCAFFOLD = "scaffold"
    DIAGRAM = "diagram"
    SCHEMA = "schema"


class Artifact(BaseModel):
    model_config = ConfigDict(extra="forbid")
    path: str
    kind: ArtifactKind
    status: ArtifactStatus


class Invocation(BaseModel):
    """The command line that produced a :class:`CliResult`.

    Attributes:
        command: The command chain minus the program name, in order, so that
            sub- and sub-sub-commands are preserved (e.g. ``["diagram", "n2"]``).
        params: Each argument and option keyed by its CLI name (``format`` for
            ``--format``), mapped to the value it was invoked with. Includes
            meta flags such as ``quiet`` and ``json``.
    """

    model_config = ConfigDict(extra="forbid")
    command: list[str]
    params: dict[str, object] = {}


class CliResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    invocation: Invocation
    success: bool
    artifacts: list[Artifact] = []
    warnings: list[Diagnostic] = []
    errors: list[Diagnostic] = []


@dataclass
class ValidateResult:
    valid: bool
    file: str
    warnings: list[Diagnostic] = field(default_factory=list)
    errors: list[Diagnostic] = field(default_factory=list)
    problem: ProblemDefinition | None = field(default=None, repr=False)
