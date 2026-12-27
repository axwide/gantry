"""Draw N2 and XDSM diagrams with GEMSEO from a problem definition."""

from __future__ import annotations

from pathlib import Path

from gemseo import create_design_space, generate_n2_plot
from gemseo.core.coupling_structure import CouplingStructure
from gemseo.formulation.factory import mdo_formulation_factory
from gemseo.scenario import EvaluationScenario, MDOScenario
from gemseo.space import DesignSpace
from gemseo.util.discipline import DummyDiscipline

from gemseo_gantry.model.data_model import Discipline, ProblemDefinition, Scenario
from gemseo_gantry.naming import xdsm_filename


def generate_n2(problem: ProblemDefinition, output_dir: Path, fmt: str = "pdf") -> None:
    """Draw the N2 diagram of the problem's disciplines.

    Args:
        problem: The problem definition.
        output_dir: The directory to write ``n2.<fmt>`` into, created if needed.
        fmt: The file format, as a matplotlib file extension.
    """
    import matplotlib

    matplotlib.use("Agg")

    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    disciplines = [
        DummyDiscipline(d.name, input_names=d.inputs, output_names=d.outputs)
        for d in problem.disciplines
    ]
    file_path = output_dir / f"n2.{fmt}"
    generate_n2_plot(disciplines, file_path=file_path, save=True, show=False)


def _build_dummy_scenario(
    problem: ProblemDefinition,
    scenario_def: Scenario,
    disc_map: dict[str, Discipline],
    scen_map: dict[str, Scenario],
) -> EvaluationScenario[DesignSpace]:
    """Build a GEMSEO scenario of dummy disciplines mirroring the nesting.

    Real disciplines become ``DummyDiscipline`` instances and each sub-scenario
    is built recursively and added as a discipline, so a bilevel root scenario
    renders its sub-scenarios.

    Args:
        problem: The parsed problem definition.
        scenario_def: The scenario to build.
        disc_map: Discipline name to model lookup.
        scen_map: Scenario name to model lookup.

    Returns:
        A GEMSEO scenario suitable for ``xdsmize``.
    """
    real_disciplines = [
        DummyDiscipline(
            disc_map[name].name,
            input_names=disc_map[name].inputs,
            output_names=disc_map[name].outputs,
        )
        for name in problem.plain_discipline_names_of(scenario_def)
    ]
    sub_scenarios = [
        _build_dummy_scenario(problem, scen_map[name], disc_map, scen_map)
        for name in problem.sub_scenario_names_of(scenario_def)
    ]
    disciplines: list[DummyDiscipline | EvaluationScenario[DesignSpace]] = [
        *real_disciplines,
        *sub_scenarios,
    ]

    # Couplings are derived from the real disciplines only; CouplingStructure
    # cannot introspect nested scenarios, whose internal couplings the chosen
    # formulation resolves on its own.
    coupling_vars = set(CouplingStructure(real_disciplines).all_couplings)
    design_vars = set(scenario_def.design_variables)

    ds = create_design_space()
    for name in sorted(coupling_vars | design_vars):
        ds.add_variable(name)

    formulation = problem.resolve_formulation(scenario_def)
    settings = mdo_formulation_factory.get_class(formulation.value).settings_class()
    if scenario_def.is_sampling_only:
        scenario = EvaluationScenario(
            disciplines,  # pyright: ignore[reportArgumentType]  # the formulation picks the sub-scenarios out of the discipline list at runtime
            ds,
            name=scenario_def.name,
            formulation_settings=settings,
        )
        # The observables are all such a scenario evaluates.
        for observable in scenario_def.observables:
            scenario.add_observable(observable)
        return scenario
    scenario = MDOScenario(
        disciplines,  # pyright: ignore[reportArgumentType]  # as above
        ds,
        name=scenario_def.name,
        formulation_settings=settings,
    )
    for objective in scenario_def.objectives:
        scenario.add_objective(objective.variable)
    for constraint in scenario_def.constraints:
        scenario.add_constraint(constraint.variable)
    return scenario


def generate_xdsm(problem: ProblemDefinition, output_dir: Path) -> list[Path]:
    """Draw one XDSM per top-level scenario of the problem.

    Args:
        problem: The problem definition.
        output_dir: The directory to write the XDSMs into, created if needed.

    Returns:
        The HTML file written for each top-level scenario, named
        ``xdsm_<scenario>.html``, in TOML order.

    Raises:
        ValueError: If the problem defines no scenario.
    """
    if not problem.scenarios:
        raise ValueError(
            "Cannot generate XDSM: no scenarios defined in the problem definition."
        )

    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    disc_map = {d.name: d for d in problem.disciplines}
    scen_map = {s.name: s for s in problem.scenarios}

    written = []
    for root in problem.root_scenarios:
        file_path = output_dir / xdsm_filename(root.module)
        scenario = _build_dummy_scenario(problem, root, disc_map, scen_map)
        scenario.xdsmize(
            directory_path=output_dir,
            file_name=file_path.stem,
            save_html=True,
            show_html=False,
        )
        written.append(file_path)
    return written
