import re
import sys
import tempfile
from pathlib import Path

import pytest

# Suppression rules shared by all basedpyright invocations in the test suite.
# These silence known false-positives caused by upstream libraries (gemseo, pydantic)
# that ship incomplete or no type stubs. They are NOT silencing real type errors.
PYRIGHT_SUPPRESS_RULES: dict[str, str] = {
    "reportMissingTypeStubs": "none",
    "reportUnknownVariableType": "none",
    "reportUnknownLambdaType": "none",
    "reportUnknownMemberType": "none",
    "reportUnknownParameterType": "none",
    "reportUnknownArgumentType": "none",
    "reportAny": "none",
    "reportExplicitAny": "none",
    "reportMissingTypeArgument": "none",
    "reportUnannotatedClassAttribute": "none",
    "reportUnusedImport": "none",
    "reportUnusedParameter": "none",
}

TOML_PATH = Path(__file__).parent / "fixtures" / "sellar.toml"
FIXTURES_DIR = Path(__file__).parent / "fixtures"


@pytest.fixture(autouse=True)
def _deterministic_console_width(monkeypatch):
    """Pin the terminal width Rich sees so panel rendering is identical everywhere.

    Rich's Console reads COLUMNS when stdout is not a TTY (as under Typer's
    CliRunner). An interactive shell exports a wide COLUMNS while CI leaves it
    unset and defaults to 80, so an assertion on rendered panel text could pass
    locally yet fail in CI when a long line is truncated with an ellipsis.
    Forcing 80 - CI's value - makes any such width-fragility reproduce locally.
    """
    monkeypatch.setenv("COLUMNS", "80")


@pytest.fixture
def tmp_wd(tmp_path, monkeypatch):
    """Run the test from a fresh temporary directory and return its path."""
    monkeypatch.chdir(tmp_path)
    return tmp_path


@pytest.fixture(scope="module")
def problem_def():
    from gemseo_gantry.parser.toml_parser import parse_toml

    return parse_toml(TOML_PATH)


@pytest.fixture(
    params=sorted(FIXTURES_DIR.glob("*.toml")),
    ids=lambda p: p.stem,
)
def all_problem_defs(request):
    from gemseo_gantry.parser.toml_parser import parse_toml

    return parse_toml(request.param)


@pytest.fixture
def temp_generated_dir():
    with tempfile.TemporaryDirectory() as temp_dir:
        temp_path = Path(temp_dir)
        gen_dir = temp_path / "generated"
        gen_dir.mkdir()
        (gen_dir / "__init__.py").write_text("", encoding="utf-8")
        sys.path.insert(0, str(temp_path))
        try:
            yield gen_dir
        finally:
            for key in list(sys.modules.keys()):
                if key == "generated" or key.startswith("generated."):
                    sys.modules.pop(key, None)
            sys.path.remove(str(temp_path))


_RAISE_NOT_IMPLEMENTED = re.compile(r"^[ \t]*raise NotImplementedError\n", re.MULTILINE)


def run_placeholder_stubs(disciplines_dir: Path) -> None:
    """Delete the ``raise NotImplementedError`` from each scaffolded stub's ``_run``.

    The stubs already build zero-filled outputs before raising, so this is the one
    edit that lets a fresh scaffold run end to end. The ``_compute_jacobian`` stub
    keeps its raise: GEMSEO doesn't call it while gradients are approximated. Tests
    that only check that generated code runs on GEMSEO use it; tests that check the
    numbers fill in real physics with ``tests/fixtures/solved/fill_in.py`` instead.
    """
    stubs = [p for p in disciplines_dir.glob("*.py") if p.name != "__init__.py"]
    assert stubs, f"no scaffolded stubs in {disciplines_dir}"
    for stub in stubs:
        run, jacobian = stub.read_text(encoding="utf-8").split("def _compute_jacobian")
        run, count = _RAISE_NOT_IMPLEMENTED.subn("", run)
        assert count == 1, f"{stub}: expected one raise NotImplementedError in _run"
        stub.write_text(f"{run}def _compute_jacobian{jacobian}", encoding="utf-8")
