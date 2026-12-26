"""Pydantic models of the problem-definition TOML, as the user writes it.

These are also the source of the JSON Schema that ``gantry schema`` writes, so a
class docstring here shows up as that section's description in editors.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from ..model.data_model import DataType, FormulationType


class TomlDiscipline(BaseModel):
    """A discipline and the names of its input and output variables."""

    model_config = ConfigDict(extra="forbid")

    inputs: list[str] = Field(default_factory=list)
    outputs: list[str] = Field(default_factory=list)


class TomlVariable(BaseModel):
    """A variable used by disciplines and scenarios."""

    model_config = ConfigDict(extra="forbid")

    name: str
    unit: str | None = None
    data_type: DataType = DataType.REAL
    dimension: int = Field(default=1, ge=1)
    description: str | None = None
    lower_bound: float | list[float] | None = None
    upper_bound: float | list[float] | None = None
    default_value: float | list[float] | str | None = None
    """A number or list of numbers, for a discrete variable one of its choices,
    or for a categorical variable one of its categories."""
    categories: list[str] | None = None
    """The labels a categorical variable can take. Only for ``categorical``."""
    choices: list[float] | None = None
    """The numbers a discrete variable can take. Only for ``discrete``."""


class TomlObjective(BaseModel):
    """An output a scenario minimizes, or maximizes.

    A scenario with several objectives optimizes all of them at once, as one
    vector objective.
    """

    model_config = ConfigDict(extra="forbid")

    variable: str
    maximize: bool = False


class TomlConstraint(BaseModel):
    """A constraint on a discipline output, such as g < 0."""

    model_config = ConfigDict(extra="forbid")

    variable: str
    operator: Literal["<", ">", "="] = "<"
    value: float = 0.0


class TomlScenario(BaseModel):
    """A scenario: its disciplines, design variables, objectives and constraints.

    A scenario without objectives samples its disciplines and records its
    observables, instead of optimizing.
    """

    model_config = ConfigDict(extra="forbid")

    design_variables: list[str]
    disciplines: list[str]
    formulation: FormulationType | None = None
    objectives: list[TomlObjective] = Field(default_factory=list)
    constraints: list[TomlConstraint] = Field(default_factory=list)
    observables: list[str] = Field(default_factory=list)


class TomlProblemDefinition(BaseModel):
    """A gemseo-gantry problem definition."""

    model_config = ConfigDict(extra="forbid")

    disciplines: dict[str, TomlDiscipline] = Field(min_length=1)
    variables: list[TomlVariable] = Field(min_length=1)
    scenarios: dict[str, TomlScenario] = Field(default_factory=dict)
