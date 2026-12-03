import numpy as np
from gemseo.util.typing import StrKeyMapping
from lib.Sellar2_base import Sellar2Base
from lib.Sellar2_io import (
    Sellar2Inputs,
    Sellar2Outputs,
)


class Sellar2(Sellar2Base):
    def _run(self, input_data: StrKeyMapping) -> StrKeyMapping:
        inputs = Sellar2Inputs.from_dict(input_data)
        z = inputs.z
        y_2 = np.abs(inputs.y_1) + z[0] + z[1]
        return Sellar2Outputs(y_2=y_2)
