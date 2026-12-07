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

    (executor,) = tmp_path.glob("execute_*.py")
    (postprocess,) = tmp_path.glob("postprocess_*.py")
    for script in (executor, postprocess):
        proc = _run(script, cwd=tmp_path)
        assert proc.returncode == 0, (
            f"{script.name} failed (exit {proc.returncode}):\n"
            f"stdout: {proc.stdout}\nstderr: {proc.stderr}"
        )
    # The post-processing script writes its plots under output/<scenario>/.
    scenario_module = postprocess.stem.removeprefix("postprocess_")
    assert list((tmp_path / "output" / scenario_module).glob("*.png"))

    from gemseo.optimization import OptimizationProblem

    ref = tomllib.loads((solved / "reference.toml").read_text())
    problem = OptimizationProblem.from_hdf(tmp_path / ref["h5"])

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
