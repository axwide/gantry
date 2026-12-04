"""Opt-in check that a discipline's code uses the I/O its TOML declares.

The grammars gantry generates come from the TOML, so they say what a discipline
*should* read and write. Nothing stops the code in `_run` from ignoring a declared
input or returning a different set of outputs. GEMSEO validates outputs against
the grammar at execution time, but an input that's declared and never used goes
unnoticed, and it still creates a coupling in every MDA the discipline joins.

[check_discipline_io][gemseo_gantry.io_check.check_discipline_io] runs the
discipline's `_run` once, on inputs that record when their values are used, and
compares what happened with the grammars. It never runs on its own: users call it,
typically from a test in their own project.

How reads are detected: every input array is wrapped in an `ndarray` subclass that
records a read when its values are touched (arithmetic and other ufuncs, `numpy`
functions, indexing, iteration and conversion to a Python scalar or list). Copies
and views of an input stay tracked. Passing an array along, storing it in a
dataclass (as the generated `Inputs.from_dict` does) or asking for its shape is not
a read. Some accesses go unrecorded, so the check can report an input as unused
when it isn't:

- a read inside a branch that the given input values don't take;
- `numpy.asarray(x)` and other conversions that hand back the plain base array
  before anything reads it, and code that leaves numpy (C extensions, `bytes(x)`).

Pass input values that exercise the branches you care about, and read inputs
through numpy operations rather than through raw buffers.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Self

import numpy as np
from numpy.typing import NDArray

if TYPE_CHECKING:
    from gemseo.discipline import Discipline


class _ReadTracker(np.ndarray):
    """An array that records a read of its input name when its values are used.

    Results of ufuncs and numpy functions are plain arrays, so a value computed
    from an input doesn't keep recording reads. Views and copies made through
    array methods keep the tracking, through `__array_finalize__`.
    """

    _input_name: str | None
    _reads: set[str] | None

    def __new__(cls, value: NDArray[Any], input_name: str, reads: set[str]) -> Self:
        """Wrap a copy of an input array.

        Args:
            value: The input value.
            input_name: The input name recorded on a read.
            reads: The set the read input names are added to.

        Returns:
            The tracked array.
        """
        obj = np.array(value, copy=True).view(cls)
        obj._input_name = input_name
        obj._reads = reads
        return obj

    def __array_finalize__(self, obj: object) -> None:
        """Carry the tracking over to views and copies."""
        self._input_name = getattr(obj, "_input_name", None)
        self._reads = getattr(obj, "_reads", None)

    def _record_read(self) -> None:
        if self._reads is not None and self._input_name is not None:
            self._reads.add(self._input_name)

    def __array_ufunc__(
        self, ufunc: np.ufunc, method: str, *inputs: Any, **kwargs: Any
    ) -> Any:
        """Record the read and compute on plain arrays."""
        inputs = _unwrap(inputs)
        if "out" in kwargs:
            # Writing into an input's copy isn't a read of it.
            kwargs["out"] = _unwrap(kwargs["out"], record=False)
        return getattr(ufunc, method)(*inputs, **kwargs)

    def __array_function__(
        self,
        func: Any,
        types: Iterable[type],
        args: Iterable[Any],
        kwargs: Mapping[str, Any],
    ) -> Any:
        """Record the read and call the numpy function on plain arrays."""
        return func(*_unwrap(tuple(args)), **_unwrap(dict(kwargs)))

    def __getitem__(self, key: Any) -> Any:
        """Record the read and index the plain array."""
        self._record_read()
        return self.view(np.ndarray)[key]

    def __iter__(self) -> Any:
        """Record the read and iterate over the plain array."""
        self._record_read()
        return iter(self.view(np.ndarray))

    def __float__(self) -> float:
        """Record the read and convert to a float."""
        self._record_read()
        return float(self.view(np.ndarray))

    def __int__(self) -> int:
        """Record the read and convert to an int."""
        self._record_read()
        return int(self.view(np.ndarray))

    def __complex__(self) -> complex:
        """Record the read and convert to a complex."""
        self._record_read()
        return complex(self.view(np.ndarray))

    def __bool__(self) -> bool:
        """Record the read and convert to a bool."""
        self._record_read()
        return bool(self.view(np.ndarray))

    def item(self, *args: Any) -> Any:
        """Record the read and return a Python scalar."""
        self._record_read()
        return self.view(np.ndarray).item(*args)

    def tolist(self) -> Any:
        """Record the read and return a nested Python list."""
        self._record_read()
        return self.view(np.ndarray).tolist()


def _unwrap(obj: Any, *, record: bool = True) -> Any:
    """Return `obj` with its tracked arrays replaced by their plain views.

    Args:
        obj: A tracked array, or a tuple, list or dict that may hold some.
        record: Whether to record a read on each tracked array found.

    Returns:
        `obj` with every tracked array replaced by its plain view.
    """
    if isinstance(obj, _ReadTracker):
        if record:
            obj._record_read()  # pyright: ignore[reportPrivateUsage]  # same module
        return obj.view(np.ndarray)
    if isinstance(obj, tuple | list):
        return type(obj)(_unwrap(item, record=record) for item in obj)
    if isinstance(obj, dict):
        return {key: _unwrap(value, record=record) for key, value in obj.items()}
    return obj


@dataclass(frozen=True)
class IOCheckReport:
    """What a discipline's code used, compared with its declared grammars."""

    discipline_name: str
    """The name of the checked discipline."""

    unused_inputs: tuple[str, ...] = field(default=())
    """Declared inputs whose values the code never read."""

    missing_outputs: tuple[str, ...] = field(default=())
    """Declared outputs the code didn't return."""

    undeclared_outputs: tuple[str, ...] = field(default=())
    """Names the code returned that aren't declared outputs."""

    @property
    def ok(self) -> bool:
        """Whether the code's I/O matches the declared grammars."""
        return not (
            self.unused_inputs or self.missing_outputs or self.undeclared_outputs
        )

    def __str__(self) -> str:
        """Describe the mismatches, one line per kind."""
        if self.ok:
            return f"{self.discipline_name}: I/O matches the declaration."
        lines = [f"{self.discipline_name}: I/O doesn't match the declaration."]
        for label, names in (
            ("Declared inputs never read", self.unused_inputs),
            ("Declared outputs not returned", self.missing_outputs),
            ("Returned outputs not declared", self.undeclared_outputs),
        ):
            if names:
                lines.append(f"  {label}: {', '.join(names)}")
        return "\n".join(lines)


class IOMismatchError(Exception):
    """Raised when a discipline's code doesn't use the I/O it declares."""

    def __init__(self, report: IOCheckReport) -> None:
        """
        Args:
            report: The report listing the mismatches.
        """  # noqa: D205, D212  # Google style: the class docstring says what it is.
        super().__init__(str(report))
        self.report = report


def check_discipline_io(
    discipline: Discipline,
    input_data: Mapping[str, Any] | None = None,
    *,
    raise_error: bool = True,
) -> IOCheckReport:
    """Run a discipline once and check its code against its declared grammars.

    The discipline's `_run` is called directly with every declared input, so the
    cache, the grammar validation and the execution statistics are bypassed and
    the discipline's own state is left as it was, apart from whatever `_run`
    itself changes. The input arrays are copies, so `_run` can't alter the
    values passed in or the grammar defaults.

    Args:
        discipline: The discipline to check, built the way the scenario builds it.
        input_data: Input values that override the grammar defaults. Inputs
            without a default must be given here.
        raise_error: Whether to raise when the code's I/O doesn't match.

    Returns:
        The report.

    Raises:
        ValueError: When a declared input has no default and isn't in
            `input_data`, or when `input_data` has a name that isn't a declared
            input.
        IOMismatchError: When the code's I/O doesn't match and `raise_error`
            is true.
    """
    input_grammar = discipline.io.input_grammar
    output_grammar = discipline.io.output_grammar
    input_names = set(input_grammar.names)
    values = dict(input_grammar.defaults)
    given = dict(input_data or {})

    unknown = sorted(set(given) - input_names)
    if unknown:
        msg = (
            f"{discipline.name}: input_data has names that aren't declared inputs: "
            f"{', '.join(unknown)}."
        )
        raise ValueError(msg)
    values.update(given)

    without_value = sorted(input_names - set(values))
    if without_value:
        msg = (
            f"{discipline.name}: these inputs have no default, so pass them in "
            f"input_data: {', '.join(without_value)}."
        )
        raise ValueError(msg)

    reads: set[str] = set()
    tracked = {
        name: _ReadTracker(np.asarray(values[name]), name, reads)
        for name in input_grammar.names
    }
    # The only way to see the raw input mapping `_run` gets. `execute` would
    # validate the inputs through pydantic first, which copies the tracked arrays.
    outputs = discipline._run(tracked) or {}  # pyright: ignore[reportPrivateUsage]

    output_names = set(output_grammar.names)
    returned = set(outputs)
    report = IOCheckReport(
        discipline_name=discipline.name,
        unused_inputs=tuple(sorted(input_names - reads)),
        missing_outputs=tuple(sorted(output_names - returned)),
        undeclared_outputs=tuple(sorted(returned - output_names)),
    )
    if raise_error and not report.ok:
        raise IOMismatchError(report)
    return report
