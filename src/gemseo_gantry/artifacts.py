"""Records of the files that generation writes or skips."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path


class ArtifactKind(StrEnum):
    """What a generated file is, used to group and report artifacts."""

    DISCIPLINE_BASE = "discipline_base"
    DISCIPLINE_GRAMMAR = "discipline_grammar"
    DISCIPLINE_IO = "discipline_io"
    DISCIPLINE_SCAFFOLD = "discipline_scaffold"
    SCENARIO = "scenario"
    EXECUTOR = "executor"
    VARIABLES = "variables"
    DESIGN_SPACE = "design_space"
    PACKAGE_INIT = "package_init"
    DIAGRAM = "diagram"
    PROBLEM_DEFINITION = "problem_definition"
    SCHEMA = "schema"
    POSTPROCESSOR = "postprocessor"


class ArtifactStatus(StrEnum):
    """Whether generation wrote a file or left an existing one alone."""

    WRITTEN = "written"
    SKIPPED = "skipped"


@dataclass
class GeneratedArtifact:
    """A file that generation wrote or skipped.

    Attributes:
        path: Where the file is.
        kind: What the file is.
        status: Whether it was written or skipped.
    """

    path: Path
    kind: ArtifactKind
    status: ArtifactStatus = ArtifactStatus.WRITTEN
