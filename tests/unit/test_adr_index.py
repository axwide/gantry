import re
from pathlib import Path

ADR_DIR = Path(__file__).parents[2] / "docs" / "adr"
ADR_FILE = re.compile(r"^(\d{4})-[a-z0-9-]+\.md$")


def _adrs() -> dict[Path, str]:
    """Map each ADR file to its four-digit number."""
    return {
        path: match.group(1)
        for path in sorted(ADR_DIR.glob("*.md"))
        if (match := ADR_FILE.match(path.name))
    }


def test_every_adr_is_in_the_index():
    index = (ADR_DIR / "README.md").read_text(encoding="utf-8")
    assert [p.name for p in _adrs() if f"]({p.name})" not in index] == []


def test_adr_numbers_are_unique_and_match_their_title():
    adrs = _adrs()
    assert len(set(adrs.values())) == len(adrs)
    for path, number in adrs.items():
        title = path.read_text(encoding="utf-8").splitlines()[0]
        assert title.startswith(f"# ADR-{number}: "), path.name


def test_only_adrs_and_known_files_in_the_folder():
    others = {p.name for p in ADR_DIR.iterdir()} - {p.name for p in _adrs()}
    assert others == {"README.md", "template.md"}
