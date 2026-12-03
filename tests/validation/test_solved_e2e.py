import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from typer.testing import CliRunner

FIXTURES = Path(__file__).parent.parent / "fixtures"
SOLVED = FIXTURES / "solved"

_cli_runner = CliRunner()


def _run(script: Path, cwd: Path) -> subprocess.CompletedProcess[str]:
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    env["PYTHONPATH"] = str(cwd)
    return subprocess.run(
        [sys.executable, str(script)],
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

    for command in (["build"], ["scaffold", "--import-root", str(tmp_path)]):
        result = _cli_runner.invoke(app, [*command, str(toml_path)])
        assert result.exit_code == 0, f"{command[0]} failed:\n{result.output}"

    # Overwrite the scaffolded stubs and executor, as a user would fill them in.
    shutil.copytree(solved, tmp_path, dirs_exist_ok=True)

    (executor,) = tmp_path.glob("execute_*.py")
    (loader,) = tmp_path.glob("load_*.py")
    for script in (executor, tmp_path / "check_optimum.py", loader):
        proc = _run(script, tmp_path)
        assert proc.returncode == 0, (
            f"{script.name} failed (exit {proc.returncode}):\n"
            f"stdout: {proc.stdout}\nstderr: {proc.stderr}"
        )
