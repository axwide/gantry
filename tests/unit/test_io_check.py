from dataclasses import dataclass

import numpy as np
import pytest
from gemseo.core.grammar.pydantic import PydanticGrammar
from gemseo.discipline import Discipline
from gemseo.util.pydantic_ndarray import NDArrayPydantic
from pydantic import BaseModel, Field

from gemseo_gantry.io_check import (
    IOCheckReport,
    IOMismatchError,
    check_discipline_io,
)


def _array(*values):
    return Field(default_factory=lambda: np.array(values, dtype=float))


class _Inputs(BaseModel):
    a: NDArrayPydantic[np.float64] = _array(1.0, 2.0)
    b: NDArrayPydantic[np.float64] = _array(3.0)


class _Outputs(BaseModel):
    y: NDArrayPydantic[np.float64]


class _Disc(Discipline):
    """A discipline whose `_run` is the function passed in."""

    def __init__(self, run, inputs=_Inputs, outputs=_Outputs):
        super().__init__("Disc")
        self.input_grammar = PydanticGrammar("in", model=inputs)
        self.output_grammar = PydanticGrammar("out", model=outputs)
        self._run_function = run

    def _run(self, input_data):
        return self._run_function(input_data)


def test_matching_discipline_passes():
    disc = _Disc(lambda d: {"y": d["a"] * d["b"]})

    report = check_discipline_io(disc)

    assert report == IOCheckReport("Disc")
    assert report.ok
    assert str(report) == "Disc: I/O matches the declaration."


def test_unused_input_raises_with_readable_message():
    disc = _Disc(lambda d: {"y": d["a"] * 2})

    with pytest.raises(IOMismatchError, match="Declared inputs never read: b") as info:
        check_discipline_io(disc)

    assert info.value.report.unused_inputs == ("b",)


def test_raise_error_false_returns_report():
    disc = _Disc(lambda d: {"z": d["a"] + d["b"]})

    report = check_discipline_io(disc, raise_error=False)

    assert not report.ok
    assert report.missing_outputs == ("y",)
    assert report.undeclared_outputs == ("z",)
    assert str(report).splitlines() == [
        "Disc: I/O doesn't match the declaration.",
        "  Declared outputs not returned: y",
        "  Returned outputs not declared: z",
    ]


def test_run_returning_none_reports_every_output_missing():
    disc = _Disc(lambda d: None)

    report = check_discipline_io(disc, raise_error=False)

    assert report.missing_outputs == ("y",)
    assert report.unused_inputs == ("a", "b")


@pytest.mark.parametrize(
    "use",
    [
        pytest.param(lambda x: x + 1, id="ufunc"),
        pytest.param(lambda x: x.sum(), id="method-reduction"),
        pytest.param(lambda x: np.dot(x, x), id="numpy-function"),
        pytest.param(lambda x: x[0], id="index"),
        pytest.param(lambda x: list(x), id="iteration"),
        pytest.param(lambda x: x.tolist(), id="tolist"),
        pytest.param(lambda x: x.item(0), id="item"),
        pytest.param(lambda x: x.copy() * 2, id="copy-then-use"),
        pytest.param(lambda x: x.T * 2, id="view-then-use"),
        pytest.param(lambda x: x.max(), id="max"),
    ],
)
def test_reads_are_recorded(use):
    def run(d):
        use(d["a"])
        return {"y": d["b"] * 1}

    assert check_discipline_io(_Disc(run)).ok


def test_scalar_conversions_are_reads():
    class Scalar(BaseModel):
        a: NDArrayPydantic[np.float64]
        b: NDArrayPydantic[np.float64]
        c: NDArrayPydantic[np.float64]

    def run(d):
        return {"y": np.array([int(d["a"]) + complex(d["b"]).real + bool(d["c"])])}

    scalars = {name: np.array(1.0) for name in "abc"}
    assert check_discipline_io(_Disc(run, inputs=Scalar), scalars).ok


@pytest.mark.parametrize(
    "touch",
    [
        pytest.param(lambda x: x.shape, id="shape"),
        pytest.param(lambda x: x.size, id="size"),
        pytest.param(lambda x: x, id="pass-along"),
        pytest.param(lambda x: x.__setitem__(0, 5.0), id="element-write"),
    ],
)
def test_touching_without_reading_values_is_not_a_read(touch):
    def run(d):
        touch(d["a"])
        return {"y": d["b"] * 1}

    report = check_discipline_io(_Disc(run), raise_error=False)

    assert report.unused_inputs == ("a",)


def test_storing_in_a_dataclass_is_not_a_read():
    @dataclass
    class Inputs:
        a: np.ndarray
        b: np.ndarray

    def run(d):
        inputs = Inputs(a=d["a"], b=d["b"])
        return {"y": inputs.b * 2}

    report = check_discipline_io(_Disc(run), raise_error=False)

    assert report.unused_inputs == ("a",)


def test_writing_into_an_input_with_out_is_not_a_read():
    def run(d):
        np.multiply(d["b"], 2.0, out=d["a"])
        return {"y": d["b"] * 1}

    report = check_discipline_io(_Disc(run), raise_error=False)

    assert report.unused_inputs == ("a",)


def test_results_are_plain_arrays():
    seen = {}

    def run(d):
        seen["y"] = d["a"] * d["b"]
        return {"y": seen["y"]}

    check_discipline_io(_Disc(run))

    assert type(seen["y"]) is np.ndarray


def test_input_data_overrides_defaults_to_reach_a_branch():
    def run(d):
        if d["a"][0] > 5:
            return {"y": d["b"] * 1}
        return {"y": d["a"] * 1}

    assert check_discipline_io(_Disc(run), raise_error=False).unused_inputs == ("b",)
    assert check_discipline_io(_Disc(run), {"a": np.array([10.0, 0.0])}).ok


def test_inputs_are_copies():
    given = np.array([1.0, 2.0])
    disc = _Disc(lambda d: (d["a"].fill(0.0), {"y": d["a"] + d["b"]})[1])

    check_discipline_io(disc, {"a": given})
    check_discipline_io(disc)

    assert list(given) == [1.0, 2.0]
    assert list(disc.io.input_grammar.defaults["a"]) == [1.0, 2.0]


def test_input_without_default_must_be_given():
    class NoDefault(BaseModel):
        a: NDArrayPydantic[np.float64]

    disc = _Disc(lambda d: {"y": d["a"] * 1}, inputs=NoDefault)

    with pytest.raises(ValueError, match="no default, so pass them in input_data: a"):
        check_discipline_io(disc)
    assert check_discipline_io(disc, {"a": np.array([1.0])}).ok


def test_unknown_input_data_name_is_rejected():
    disc = _Disc(lambda d: {"y": d["a"] * d["b"]})

    with pytest.raises(ValueError, match="aren't declared inputs: typo"):
        check_discipline_io(disc, {"typo": np.array([1.0])})
