from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from typing import TYPE_CHECKING

from pydantic import BaseModel, ConfigDict

from gemseo_gantry.artifacts import ArtifactKind, ArtifactStatus
from gemseo_gantry.diagnostics import Diagnostic, DiagnosticCode

if TYPE_CHECKING:  # pragma: no cover
    from ..model.data_model import ProblemDefinition

__all__ = [
    "Artifact",
    "CliFailure",
    "CliResult",
    "Command",
    "Diagnostic",
    "DiagnosticCode",
    "Invocation",
    "NextStep",
    "ValidateResult",
]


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


class NextStep(BaseModel):
    """A command the user can run next, such as the generated executor.

    Attributes:
        description: What the command does, e.g. ``"Run execute_sellar.py"``.
        command: The shell command, with paths relative to the working directory.
    """

    model_config = ConfigDict(extra="forbid")
    description: str
    command: str


class CliResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    invocation: Invocation
    success: bool
    artifacts: list[Artifact] = []
    warnings: list[Diagnostic] = []
    errors: list[Diagnostic] = []
    next_steps: list[NextStep] = []


@dataclass
class ValidateResult:
    valid: bool
    file: str
    warnings: list[Diagnostic] = field(default_factory=list)
    errors: list[Diagnostic] = field(default_factory=list)
    problem: ProblemDefinition | None = field(default=None, repr=False)
