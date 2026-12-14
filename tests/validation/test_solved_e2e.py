import os
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest
from typer.testing import CliRunner

FIXTURES = Path(__file__).parent.parent / "fixtures"
SOLVED = FIXTURES / "solved"

_cli_runner = CliRunner()


def _run(*args: str | Path, cwd: Path) -> subprocess.CompletedProcess[str]:
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    env["PYTHONPATH"] = str(cwd)
    return subprocess.run(
        [sys.executable, *map(str, args)],
        check=False,
        cwd=cwd,
        capture_output=True,
        text=True,
        env=env,
    )


@pytest.mark.parametrize(
    "solved", sorted(p for p in SOLVED.iterdir() if p.is_dir()), ids=lambda p: p.name
)
def test_solved_project_reaches_reference_optimum(solved, tmp_path):
    """build -> scaffold -> fill in the real physics -> run -> reference optimum.

    The other end-to-end tests run placeholder stubs, so they only show that
    generated code runs. These show it computes the right thing: a GEMSEO
    release that changes what the generated scenario solves moves the optimum.
    """
    from gemseo_gantry.cli.main import app

    toml_path = tmp_path / f"{solved.name}.toml"
    shutil.copy(FIXTURES / toml_path.name, toml_path)

    for command in (["build"], ["scaffold"]):
        result = _cli_runner.invoke(app, [*command, str(toml_path)])
        assert result.exit_code == 0, f"{command[0]} failed:\n{result.output}"

    # Edit the scaffolded stubs and executor in place, as a user would.
    fill_in = _run(SOLVED / "fill_in.py", solved, tmp_path, cwd=tmp_path)
    assert fill_in.returncode == 0, f"fill_in.py failed:\n{fill_in.stderr}"

    # A problem with several top-level scenarios has a pair of scripts for each.
    executors = sorted(tmp_path.glob("execute_*.py"))
    postprocessors = sorted(tmp_path.glob("postprocess_*.py"))
    assert executors
    # Every top-level scenario gets both scripts.
    assert [p.stem.removeprefix("postprocess_") for p in postprocessors] == [
        p.stem.removeprefix("execute_") for p in executors
    ]
    for script in (*executors, *postprocessors):
        proc = _run(script, cwd=tmp_path)
        assert proc.returncode == 0, (
            f"{script.name} failed (exit {proc.returncode}):\n"
            f"stdout: {proc.stdout}\nstderr: {proc.stderr}"
        )
    # Each post-processing script writes its plots under output/<scenario>/.
    for postprocess in postprocessors:
        scenario_module = postprocess.stem.removeprefix("postprocess_")
        assert list((tmp_path / "output" / scenario_module).glob("*.png"))

    from gemseo.optimization import OptimizationProblem

    results = tomllib.loads((solved / "reference.toml").read_text())["results"]
    assert {ref["h5"] for ref in results} == {
        f"{p.stem.removeprefix('execute_')}.h5" for p in executors
    }
    for ref in results:
        _check_result(ref, OptimizationProblem.from_hdf(tmp_path / ref["h5"]))


def _check_result(ref, problem):
    """Compare one run with its reference optimum or Pareto front."""

    def approx(expected):
        return pytest.approx(expected, rel=ref["rtol"], abs=ref["atol"])

    if "pareto" in ref:
        from gemseo.algos.pareto.pareto_front import ParetoFront

        front = ParetoFront.from_optimization_problem(problem)
        assert len(front.f_optima) >= ref["pareto"]["min_points"]
        assert front.f_anchors.tolist() == [
            approx(anchor) for anchor in ref["pareto"]["anchors"]
        ]
        return

    solution = problem.solution
    assert solution is not None
    assert solution.is_feasible
    assert solution.f_opt == approx(ref["objective"])
    design = problem.design_space.convert_array_to_dict(solution.x_opt)
    for name, expected in ref["design"].items():
        assert list(design[name]) == approx(expected), name
