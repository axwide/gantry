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


_UNBOUNDED = """\
[disciplines.d]
inputs = ["x", "n"]
outputs = ["y"]

[scenarios.s]
design_variables = ["x", "n"]
disciplines = ["d"]
observables = ["y"]

[[variables]]
name = "x"

[[variables]]
name = "n"
data_type = "integer"

[[variables]]
name = "y"
"""


def test_custom_doe_samples_unbounded_design_variables(tmp_path):
    """Swapping LHS for CustomDOE works, as the missing-bounds warning says."""
    from gemseo import import_database

    app = _get_app()
    toml_path = tmp_path / "problem.toml"
    toml_path.write_text(_UNBOUNDED, encoding="utf-8")
    for command in ("build", "scaffold"):
        result = _cli_runner.invoke(app, [command, str(toml_path)])
        assert result.exit_code == 0, f"{command} failed:\n{result.output}"
        assert "unbounded_doe_variable" in result.output
    run_placeholder_stubs(tmp_path / "disciplines")

    executor = tmp_path / "execute_s.py"
    lhs_text = executor.read_text(encoding="utf-8")
    assert "LHS_Settings(n_samples=3)" in lhs_text
    custom_text = (
        lhs_text.replace(
            "LHS_Settings(n_samples=3)",
            "CustomDOE_Settings(samples=np.array([[0.5, 3], [70.0, -4]]))",
        )
        .replace("import LHS_Settings", "import CustomDOE_Settings")
        .replace("from pathlib", "import numpy as np\nfrom pathlib", 1)
    )

    def execute(text):
        executor.write_text(text, encoding="utf-8")
        return subprocess.run(
            [sys.executable, str(executor)],
            check=False,
            cwd=tmp_path,
            capture_output=True,
            text=True,
            env={**_clean_env(), "PYTHONPATH": str(tmp_path)},
        )

    # The placeholder fails, which is what the warning is for.
    proc = execute(lhs_text)
    assert proc.returncode != 0
    assert "unbounded" in proc.stderr

    proc = execute(custom_text)
    assert proc.returncode == 0, proc.stderr
    samples = import_database(tmp_path / "s.h5").to_dataset()
    # The sample columns follow the order of the variables in the TOML.
    values = {
        name: samples.get_view(variable_names=name).to_numpy().ravel().tolist()
        for name in ("x", "n")
    }
    assert values == {"x": [0.5, 70.0], "n": [3, -4]}
