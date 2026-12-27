import re
import subprocess
import sys

import numpy as np
import pytest
from typer.testing import CliRunner

from tests.conftest import FIXTURES_DIR, run_placeholder_stubs

_cli_runner = CliRunner()


def _get_app():
    from gemseo_gantry.cli.main import app

    return app


def _clean_env() -> dict[str, str]:
    import os

    return {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}


def test_scaffold_e2e_workflow(tmp_path):
    """Full pipeline: init -> build -> scaffold -> execute -> load.

    Verifies that the template TOML produced by `init` can be built, scaffolded,
    executed as an optimization once the stubs' ``raise NotImplementedError`` is
    deleted, and the resulting HDF5 file loaded, with no other edit to generated
    code. Also verifies that the template's observable (the coupling variable
    ``z``, which is neither an objective, constraint, nor design variable) is
    recorded during the run and surfaces in the loaded post-processing dataset.
    """
    app = _get_app()
    toml_path = tmp_path / "problem.toml"

    result = _cli_runner.invoke(app, ["init", str(toml_path)])
    assert result.exit_code == 0, f"init failed:\n{result.output}"
    assert toml_path.exists()

    result = _cli_runner.invoke(app, ["build", str(toml_path)])
    assert result.exit_code == 0, f"build failed:\n{result.output}"
    assert (tmp_path / "lib").is_dir()

    result = _cli_runner.invoke(
        app,
        ["scaffold", str(toml_path)],
    )
    assert result.exit_code == 0, f"scaffold failed:\n{result.output}"
    assert (tmp_path / "disciplines").is_dir()
    run_placeholder_stubs(tmp_path / "disciplines")

    execute_script = next(tmp_path.glob("execute_*.py"), None)
    postprocess_script = next(tmp_path.glob("postprocess_*.py"), None)
    assert execute_script is not None, "No execute_*.py was generated"
    assert postprocess_script is not None, "No postprocess_*.py was generated"

    env = {**_clean_env(), "PYTHONPATH": str(tmp_path)}

    proc = subprocess.run(
        [sys.executable, str(execute_script)],
        check=False,
        cwd=tmp_path,
        capture_output=True,
        text=True,
        env=env,
    )
    assert proc.returncode == 0, (
        f"execute script failed (exit {proc.returncode}):\n"
        f"stdout: {proc.stdout}\nstderr: {proc.stderr}"
    )
    assert list(tmp_path.glob("*.h5")), "execute script did not produce an HDF5 file"

    proc = subprocess.run(
        [sys.executable, str(postprocess_script)],
        check=False,
        cwd=tmp_path,
        capture_output=True,
        text=True,
        env=env,
    )
    assert proc.returncode == 0, (
        f"post-processing script failed (exit {proc.returncode}):\n"
        f"stdout: {proc.stdout}\nstderr: {proc.stderr}"
    )
    assert proc.stdout.strip(), "post-processing script produced no output"

    # The observable ``z`` must appear in the post-processing dataset. Matched as
    # a whole word so the "z" inside log noise (e.g. "optimization") can't pass it.
    assert re.search(r"\bz\b", proc.stdout), (
        f"observable 'z' not found in post-processing output:\n{proc.stdout}"
    )


_TWO_OBJECTIVES = """\
[disciplines.d]
inputs = ["x"]
outputs = ["f1", "f2"]

[scenarios.s]
design_variables = ["x"]
disciplines = ["d"]
objectives = [{ variable = "f1" }, { variable = "f2", maximize = true }]

[[variables]]
name = "x"
unit = "-"
data_type = "real"
dimension = 1
lower_bound = 0.0
upper_bound = 1.0
default_value = 0.5

[[variables]]
name = "f1"
unit = "-"
data_type = "real"
dimension = 1

[[variables]]
name = "f2"
unit = "-"
data_type = "real"
dimension = 1
"""


def test_scaffold_e2e_two_objectives(tmp_path):
    """A two-objective scaffold runs as generated, MNBI placeholder included.

    The post-processing script loads the run and reports the stacked objective.
    The numbers are checked by the binh_korn solved project instead.
    """
    app = _get_app()
    toml_path = tmp_path / "problem.toml"
    toml_path.write_text(_TWO_OBJECTIVES, encoding="utf-8")
    for command in ("build", "scaffold"):
        result = _cli_runner.invoke(app, [command, str(toml_path)])
        assert result.exit_code == 0, f"{command} failed:\n{result.output}"
    run_placeholder_stubs(tmp_path / "disciplines")

    env = {**_clean_env(), "PYTHONPATH": str(tmp_path)}
    outputs = []
    for script in ("execute_s.py", "postprocess_s.py"):
        proc = subprocess.run(
            [sys.executable, str(tmp_path / script)],
            check=False,
            cwd=tmp_path,
            capture_output=True,
            text=True,
            env=env,
        )
        assert proc.returncode == 0, (
            f"{script} failed (exit {proc.returncode}):\n"
            f"stdout: {proc.stdout}\nstderr: {proc.stderr}"
        )
        outputs.append(proc.stdout)
    assert "MNBI_Settings(" in (tmp_path / "execute_s.py").read_text()
    # f2 is maximized, so GEMSEO names the stacked objective with -f2.
    assert re.search(r"Objective:\s+f1_-f2\b", outputs[1]), outputs[1]


# A sub-scenario optimized at every sample of its parent, which has no
# objective. The parent's design variable z has no default_value.
_SAMPLED_BILEVEL = """\
[disciplines.inner]
inputs = ["z", "u"]
outputs = ["f"]

[disciplines.outer]
inputs = ["z", "f"]
outputs = ["g"]

[scenarios.sub]
design_variables = ["u"]
disciplines = ["inner"]
objectives = [{ variable = "f" }]

[scenarios.sweep]
design_variables = ["z"]
disciplines = ["sub", "outer"]
observables = ["f", "g"]

[[variables]]
name = "z"
lower_bound = 0.0
upper_bound = 1.0

[[variables]]
name = "u"
lower_bound = 0.0
upper_bound = 1.0
default_value = 0.5

[[variables]]
name = "f"

[[variables]]
name = "g"
"""


@pytest.mark.parametrize(
    ("toml", "scenario", "names"),
    [
        (
            (FIXTURES_DIR / "sampling_only.toml").read_text(encoding="utf-8"),
            "wing_sweep",
            ["span", "material", "drag", "deflection"],
        ),
        (_SAMPLED_BILEVEL, "sweep", ["z", "f", "g"]),
    ],
    ids=["single_level", "bilevel"],
)
def test_scaffold_e2e_without_an_objective(tmp_path, toml, scenario, names):
    """A scenario without an objective is sampled, and its samples load back."""
    app = _get_app()
    toml_path = tmp_path / "problem.toml"
    toml_path.write_text(toml, encoding="utf-8")
    for command in ("build", "scaffold"):
        result = _cli_runner.invoke(app, [command, str(toml_path)])
        assert result.exit_code == 0, f"{command} failed:\n{result.output}"
    run_placeholder_stubs(tmp_path / "disciplines")

    env = {**_clean_env(), "PYTHONPATH": str(tmp_path)}
    stdout = ""
    for script in (f"execute_{scenario}.py", f"postprocess_{scenario}.py"):
        proc = subprocess.run(
            [sys.executable, str(tmp_path / script)],
            check=False,
            cwd=tmp_path,
            capture_output=True,
            text=True,
            env=env,
        )
        assert proc.returncode == 0, (
            f"{script} failed (exit {proc.returncode}):\n"
            f"stdout: {proc.stdout}\nstderr: {proc.stderr}"
        )
        stdout = proc.stdout
    assert "Samples: 3" in stdout
    for name in names:
        assert re.search(rf"\b{name}\b", stdout), f"{name!r} not in:\n{stdout}"
    assert (tmp_path / "output" / scenario / "pair_plot.png").is_file()


_SAMPLED_BILEVEL_PHYSICS = {
    # Lowest at u = z, where f = z.
    "inner": '"f": (input_data["u"] - input_data["z"]) ** 2 + input_data["z"]',
    "outer": '"g": input_data["z"] + input_data["f"]',
}


@pytest.mark.parametrize("formulation", ["BiLevel", "BiLevelBCD"])
def test_sub_scenario_is_optimized_at_every_sample(tmp_path, formulation):
    """A sampled parent gets its sub-scenario's optimum for each of its samples."""
    from gemseo import import_database

    app = _get_app()
    toml_path = tmp_path / "problem.toml"
    toml_path.write_text(
        _SAMPLED_BILEVEL.replace(
            'disciplines = ["sub", "outer"]',
            f'disciplines = ["sub", "outer"]\nformulation = "{formulation}"',
        ),
        encoding="utf-8",
    )
    for command in ("build", "scaffold"):
        result = _cli_runner.invoke(app, [command, str(toml_path)])
        assert result.exit_code == 0, f"{command} failed:\n{result.output}"
    for module, output in _SAMPLED_BILEVEL_PHYSICS.items():
        name = module.capitalize()
        (tmp_path / "disciplines" / f"{module}.py").write_text(
            f"from lib.{module}_base import {name}Base\n\n\n"
            f"class {name}({name}Base):\n"
            f"    def _run(self, input_data):\n"
            f"        return {{{output}}}\n",
            encoding="utf-8",
        )
    # Enough iterations for the sub-optimization to converge.
    executor = tmp_path / "execute_sweep.py"
    text = executor.read_text(encoding="utf-8")
    assert "SLSQP_Settings(max_iter=3)" in text
    executor.write_text(text.replace("max_iter=3", "max_iter=20"), encoding="utf-8")

    proc = subprocess.run(
        [sys.executable, str(executor)],
        check=False,
        cwd=tmp_path,
        capture_output=True,
        text=True,
        env={**_clean_env(), "PYTHONPATH": str(tmp_path)},
    )
    assert proc.returncode == 0, proc.stderr

    samples = import_database(tmp_path / "sweep.h5").to_dataset()
    z, u, f, g = (
        samples.get_view(variable_names=name).to_numpy().ravel() for name in "zufg"
    )
    assert len(set(z)) == 3
    # The sub-scenario starts from u = 0.5, so u = z only holds if it ran each time.
    np.testing.assert_allclose(u, z, atol=1e-3)
    np.testing.assert_allclose(f, z, atol=1e-5)
    np.testing.assert_allclose(g, 2 * z, atol=1e-5)


# Design variables as (TOML settings, bounds to add, two samples for CustomDOE).
_REAL = ("default_value = 1.0", "lower_bound = 0.0\nupper_bound = 9.0", [0.5, 70.0])
_REAL_NO_UPPER = (
    "default_value = 1.0\nlower_bound = 0.0",
    "upper_bound = 9.0",
    [0.5, 70.0],
)
_REAL_NO_LOWER = (
    "default_value = 1.0\nupper_bound = 9.0",
    "lower_bound = 0.0",
    [0.5, -70.0],
)
_INTEGER = (
    'data_type = "integer"\ndefault_value = 1',
    "lower_bound = 0\nupper_bound = 9",
    [3, -4],
)
_BOUNDED_INTEGER = (f"{_INTEGER[0]}\n{_INTEGER[1]}", "", [3, 4])
_DISCRETE = (
    'data_type = "discrete"\nchoices = [1.0, 2.5]\ndefault_value = 1.0',
    "",
    [2.5, 1.0],
)
# CustomDOE takes the position of a category, and the results give its label.
_CATEGORICAL = (
    'data_type = "categorical"\ncategories = ["steel", "wood"]\ndefault_value = "steel"',
    "",
    [1, 0],
)
_LABELS = ["steel", "wood"]

_UNBOUNDED_CASES = {
    # Sampled for lack of an objective, whatever the variable types.
    "no_objective-real": (False, [_REAL]),
    "no_objective-real_without_upper_bound": (False, [_REAL_NO_UPPER]),
    "no_objective-real_without_lower_bound": (False, [_REAL_NO_LOWER]),
    "no_objective-integer": (False, [_INTEGER]),
    "no_objective-discrete_and_real": (False, [_DISCRETE, _REAL]),
    "no_objective-categorical_and_real": (False, [_CATEGORICAL, _REAL]),
    # Sampled despite the objective, because of a variable's type.
    "objective-integer": (True, [_INTEGER]),
    "objective-bounded_integer_and_real": (True, [_BOUNDED_INTEGER, _REAL]),
    "objective-discrete_and_real": (True, [_DISCRETE, _REAL]),
    "objective-discrete_and_integer": (True, [_DISCRETE, _INTEGER]),
    "objective-categorical_and_real": (True, [_CATEGORICAL, _REAL]),
    "objective-categorical_and_integer": (True, [_CATEGORICAL, _INTEGER]),
}


_SUM_DISCIPLINE = """\
import numpy as np
from lib.d_base import DBase


class D(DBase):
    def _run(self, input_data):
        numbers = (len(v) if isinstance(v, str) else v[0] for v in input_data.values())
        return {"y": np.array([float(sum(numbers))])}
"""


def _scaffold_sampled_project(directory, has_objective, variables, *, bounded):
    """Build and scaffold a scenario over the variables; return scaffold's output."""
    names = [f"v{i}" for i in range(len(variables))]
    recorded = 'objectives = [{ variable = "y" }]' if has_objective else ""
    toml = (
        f'[disciplines.d]\ninputs = {names}\noutputs = ["y"]\n\n'
        f'[scenarios.s]\ndesign_variables = {names}\ndisciplines = ["d"]\n'
        f"{recorded or 'observables = ["y"]'}\n\n"
        '[[variables]]\nname = "y"\n'
    )
    for name, (settings, bounds, _) in zip(names, variables, strict=True):
        toml += f'\n[[variables]]\nname = "{name}"\n{settings}\n'
        toml += f"{bounds}\n" if bounded else ""
    directory.mkdir()
    toml_path = directory / "problem.toml"
    toml_path.write_text(toml, encoding="utf-8")
    for command in ("build", "scaffold"):
        result = _cli_runner.invoke(_get_app(), [command, str(toml_path)])
        assert result.exit_code == 0, f"{command} failed:\n{result.output}"
    # The scatter plot of a run with an objective can't draw a constant output, so
    # the placeholder's zeros won't do.
    (directory / "disciplines" / "d.py").write_text(_SUM_DISCIPLINE, encoding="utf-8")
    return result.output


def _run_scripts(directory, *scripts):
    """Run scripts one after the other in a single process, which is faster."""
    code = "import runpy, sys\nfor s in sys.argv[1:]: runpy.run_path(s, run_name='__main__')"
    return subprocess.run(
        [sys.executable, "-c", code, *scripts],
        check=False,
        cwd=directory,
        capture_output=True,
        text=True,
        env={**_clean_env(), "PYTHONPATH": str(directory)},
    )


@pytest.mark.parametrize(
    ("has_objective", "variables"), _UNBOUNDED_CASES.values(), ids=_UNBOUNDED_CASES
)
def test_both_fixes_for_missing_bounds_work(tmp_path, has_objective, variables):
    """The missing-bounds warning is right: LHS fails, and either fix it names works."""
    from gemseo import import_database

    # Without the bounds, gantry warns and its LHS placeholder fails.
    unbounded = tmp_path / "unbounded"
    output = _scaffold_sampled_project(
        unbounded, has_objective, variables, bounded=False
    )
    assert "unbounded_doe_variable" in output
    proc = _run_scripts(unbounded, "execute_s.py")
    assert proc.returncode != 0
    assert "of the design space are unbounded" in proc.stderr

    # Fix 1: add the bounds.
    bounded = tmp_path / "bounded"
    output = _scaffold_sampled_project(bounded, has_objective, variables, bounded=True)
    assert "unbounded_doe_variable" not in output
    proc = _run_scripts(bounded, "execute_s.py", "postprocess_s.py")
    assert proc.returncode == 0, proc.stderr

    # Fix 2: replace LHS with CustomDOE.
    executor = unbounded / "execute_s.py"
    text = executor.read_text(encoding="utf-8")
    samples = [list(row) for row in zip(*(v[2] for v in variables), strict=True)]
    for old, new in (
        ("from pathlib", "import numpy as np\nfrom pathlib"),
        ("import LHS_Settings", "import CustomDOE_Settings"),
        (
            "LHS_Settings(n_samples=3)",
            f"CustomDOE_Settings(samples=np.array({samples}))",
        ),
    ):
        assert text.count(old) == 1
        text = text.replace(old, new)
    executor.write_text(text, encoding="utf-8")
    proc = _run_scripts(unbounded, "execute_s.py", "postprocess_s.py")
    assert proc.returncode == 0, proc.stderr

    dataset = import_database(unbounded / "s.h5").to_dataset()
    for index, variable in enumerate(variables):
        expected = variable[2]
        if variable is _CATEGORICAL:
            expected = [_LABELS[position] for position in expected]
        values = dataset.get_view(variable_names=f"v{index}").to_numpy().ravel()
        assert values.tolist() == expected
