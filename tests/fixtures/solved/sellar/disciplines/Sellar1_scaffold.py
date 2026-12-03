import numpy as np
from gemseo.util.typing import StrKeyMapping
from lib.Sellar1_base import Sellar1Base
from lib.Sellar1_io import (
    Sellar1Inputs,
    Sellar1Outputs,
)


class Sellar1(Sellar1Base):
    def _run(self, input_data: StrKeyMapping) -> StrKeyMapping:
        inputs = Sellar1Inputs.from_dict(input_data)
        z = inputs.z
        y_1 = np.sqrt(np.maximum(0.0, z[0] ** 2 + z[1] + inputs.x_1 - 0.2 * inputs.y_2))
        return Sellar1Outputs(y_1=y_1)
