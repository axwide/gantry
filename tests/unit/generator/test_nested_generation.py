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


def test_top_level_only_constraint_stays_at_the_system_level(tmp_path: Path):
    # y_11 comes from the structure sub-scenario; g_4 only from the system's
    # own mission discipline, so no sub-scenario could take it.
    text = SOBIESKI.read_text().replace('outputs = ["y_4"]', 'outputs = ["y_4", "g_4"]')
    text += (
        '\n[[variables]]\nname = "g_4"\nunit = "-"\ndata_type = "float"\n'
        "dimension = 1\n"
        "\n[[scenarios.system_scenario.constraints]]\n"
        'variable = "g_4"\noperator = "<"\nvalue = 0.0\n'
        "\n[[scenarios.system_scenario.constraints]]\n"
        'variable = "y_11"\noperator = "<"\nvalue = 1.0\n'
    )
    toml = tmp_path / "problem.toml"
    toml.write_text(text)
    generate_lib(validate_toml(toml).problem, tmp_path)
    system_src = (tmp_path / "lib" / "system_scenario.py").read_text()
    blocks = system_src.split("scenario.add_constraint(")[1:]
    by_var = {block.split(",")[0].strip(): block for block in blocks}
    assert "apply_to_sub_level=False" in by_var["Var.G_4"]
    assert "apply_to_sub_level" not in by_var["Var.Y_11"]


def test_mdf_scenario_constraints_have_no_placement(tmp_path: Path):
    problem = validate_toml(SOBIESKI).problem
    generate_lib(problem, tmp_path)
    assert (
        "apply_to_sub_level"
        not in (tmp_path / "lib" / "structure_scenario.py").read_text()
    )
