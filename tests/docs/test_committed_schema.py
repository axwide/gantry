from pathlib import Path

from gemseo_gantry.schema import SCHEMA_DIRNAME, SCHEMA_FILENAME, schema_json

COMMITTED = Path(__file__).parents[2] / SCHEMA_DIRNAME / SCHEMA_FILENAME


def test_committed_repo_schema_is_current():
    assert COMMITTED.exists(), "run `uv run gantry schema --force` to regenerate it"
    assert COMMITTED.read_text(encoding="utf-8") == schema_json(), (
        "Committed schema is stale. Regenerate with `uv run gantry schema --force`."
    )
