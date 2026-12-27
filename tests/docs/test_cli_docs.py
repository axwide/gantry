from pathlib import Path

from gemseo_gantry.cli._result import DiagnosticCode

CLI_DOCS = Path(__file__).parents[2] / "docs" / "cli.md"


def test_every_diagnostic_code_is_documented():
    docs = CLI_DOCS.read_text(encoding="utf-8")
    assert [c for c in DiagnosticCode if f"| `{c}` |" not in docs] == []
