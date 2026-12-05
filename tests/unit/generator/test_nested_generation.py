from pathlib import Path

from gemseo_gantry.generator.lib_generator import generate_lib
from gemseo_gantry.generator.scaffold_generator import (
    generate_disciplines,
    generate_scenario_executor,
)
from gemseo_gantry.validation.pipeline import validate_toml

SOBIESKI = Path(__file__).parents[2] / "fixtures/sobieski.toml"


def test_nested_lib_emits_subscenarios_dataclass(tmp_path: Path):
    problem = validate_toml(SOBIESKI).problem
    generate_lib(problem, tmp_path)
    system_src = (tmp_path / "lib" / "system_scenario.py").read_text()
    assert "class SystemScenarioSubScenarios:" in system_src
    assert "StructureScenario: MDOScenario" in system_src
    assert "AerodynamicsScenario: MDOScenario" in system_src
    assert "PropulsionScenario: MDOScenario" in system_src
    assert "Mission: Discipline" in system_src


def test_nested_emits_single_root_executor(tmp_path: Path):
    problem = validate_toml(SOBIESKI).problem
    (tmp_path / "lib").mkdir()
    (tmp_path / "lib" / "__init__.py").touch()
    generate_disciplines(problem, tmp_path / "lib", lib_dir=tmp_path / "lib")
    out = generate_scenario_executor(
        problem,
        tmp_path,
        lib_dir=tmp_path / "lib",
        disciplines_dir=tmp_path / "lib",
    )
    written = {p.path.name for p in out if p.path.name.startswith("execute_")}
    assert written == {"execute_system_scenario.py"}
