from pathlib import Path

from disciplines.Sellar1_scaffold import Sellar1
from disciplines.Sellar2_scaffold import Sellar2
from disciplines.SellarSystem_scaffold import SellarSystem
from gemseo.formulation import MDF_Settings
from gemseo.optimization import SLSQP_Settings
from lib.Sellar import (
    SellarDisciplines,
    construct_Sellar,
)


def execute_Sellar():
    sellar = construct_Sellar(
        disciplines=SellarDisciplines(
            Sellar1=Sellar1(),
            Sellar2=Sellar2(),
            SellarSystem=SellarSystem(),
        ),
        formulation_settings_model=MDF_Settings(),
    )

    # No analytic Jacobians: approximate the gradients by finite differences.
    sellar.set_differentiation_method(sellar.DifferentiationMethod.FINITE_DIFFERENCES)
    _ = sellar.execute(SLSQP_Settings(max_iter=100))
    return sellar


def main() -> None:
    scenario = execute_Sellar()
    scenario.to_hdf(Path(__file__).parent / "Sellar.h5")


if __name__ == "__main__":
    main()
