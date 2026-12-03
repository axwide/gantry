from pathlib import Path

from disciplines.Aerodynamics_scaffold import Aerodynamics
from disciplines.Mission_scaffold import Mission
from disciplines.Propulsion_scaffold import Propulsion
from disciplines.Structure_scaffold import Structure
from gemseo.formulation import BiLevelBCD_Settings, MDF_Settings
from gemseo.optimization import COBYQA_Settings, SLSQP_Settings
from lib.AerodynamicsScenario import (
    AerodynamicsScenarioDisciplines,
    construct_AerodynamicsScenario,
)
from lib.PropulsionScenario import (
    PropulsionScenarioDisciplines,
    construct_PropulsionScenario,
)
from lib.StructureScenario import (
    StructureScenarioDisciplines,
    construct_StructureScenario,
)
from lib.SystemScenario import (
    SystemScenarioDisciplines,
    SystemScenarioSubScenarios,
    construct_SystemScenario,
)


def execute_SystemScenario():
    structure_scenario = construct_StructureScenario(
        disciplines=StructureScenarioDisciplines(
            Structure=Structure(),
        ),
        formulation_settings_model=MDF_Settings(),
    )
    # No analytic Jacobians: approximate the gradients by finite differences.
    structure_scenario.set_differentiation_method(
        structure_scenario.DifferentiationMethod.FINITE_DIFFERENCES
    )
    structure_scenario.set_algorithm(SLSQP_Settings(max_iter=30))

    aerodynamics_scenario = construct_AerodynamicsScenario(
        disciplines=AerodynamicsScenarioDisciplines(
            Aerodynamics=Aerodynamics(),
        ),
        formulation_settings_model=MDF_Settings(),
    )
    # No analytic Jacobians: approximate the gradients by finite differences.
    aerodynamics_scenario.set_differentiation_method(
        aerodynamics_scenario.DifferentiationMethod.FINITE_DIFFERENCES
    )
    aerodynamics_scenario.set_algorithm(SLSQP_Settings(max_iter=30))

    propulsion_scenario = construct_PropulsionScenario(
        disciplines=PropulsionScenarioDisciplines(
            Propulsion=Propulsion(),
        ),
        formulation_settings_model=MDF_Settings(),
    )
    # No analytic Jacobians: approximate the gradients by finite differences.
    propulsion_scenario.set_differentiation_method(
        propulsion_scenario.DifferentiationMethod.FINITE_DIFFERENCES
    )
    propulsion_scenario.set_algorithm(SLSQP_Settings(max_iter=30))

    system_scenario = construct_SystemScenario(
        disciplines=SystemScenarioDisciplines(
            Mission=Mission(),
        ),
        sub_scenarios=SystemScenarioSubScenarios(
            AerodynamicsScenario=aerodynamics_scenario,
            PropulsionScenario=propulsion_scenario,
            StructureScenario=structure_scenario,
        ),
        formulation_settings_model=BiLevelBCD_Settings(),
    )

    _ = system_scenario.execute(COBYQA_Settings(max_iter=50))
    return system_scenario


def main() -> None:
    scenario = execute_SystemScenario()
    scenario.to_hdf(Path(__file__).parent / "SystemScenario.h5")


if __name__ == "__main__":
    main()
