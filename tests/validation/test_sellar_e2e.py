import os
import shutil
import subprocess
import sys
from pathlib import Path

from typer.testing import CliRunner

PROJECT = Path(__file__).parent.parent / "fixtures" / "sellar_project"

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


def test_sellar_reaches_known_optimum(tmp_path):
    """build -> scaffold -> fill in the real Sellar physics -> run -> known optimum.

    The other end-to-end tests run placeholder stubs, so they only show that
    generated code runs. This one shows it computes the right thing: a GEMSEO
    release that changes what the generated scenario solves moves the optimum.
    """
    from gemseo_gantry.cli.main import app

    toml_path = tmp_path / "sellar.toml"
    shutil.copy(PROJECT / "sellar.toml", toml_path)

    for command in (["build"], ["scaffold", "--import-root", str(tmp_path)]):
        result = _cli_runner.invoke(app, [*command, str(toml_path)])
        assert result.exit_code == 0, f"{command[0]} failed:\n{result.output}"

    # Overwrite the scaffolded stubs and executor, as a user would fill them in.
    shutil.copytree(
        PROJECT / "disciplines", tmp_path / "disciplines", dirs_exist_ok=True
    )
    for name in ("execute_Sellar.py", "check_optimum.py"):
        shutil.copy(PROJECT / name, tmp_path / name)

    for script in ("execute_Sellar.py", "check_optimum.py", "load_Sellar.py"):
        proc = _run(tmp_path / script, tmp_path)
        assert proc.returncode == 0, (
            f"{script} failed (exit {proc.returncode}):\n"
            f"stdout: {proc.stdout}\nstderr: {proc.stderr}"
        )
