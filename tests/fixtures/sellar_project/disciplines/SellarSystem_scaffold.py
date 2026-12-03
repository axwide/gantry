import numpy as np
from gemseo.util.typing import StrKeyMapping
from lib.SellarSystem_base import SellarSystemBase
from lib.SellarSystem_io import (
    SellarSystemInputs,
    SellarSystemOutputs,
)


class SellarSystem(SellarSystemBase):
    def _run(self, input_data: StrKeyMapping) -> StrKeyMapping:
        inputs = SellarSystemInputs.from_dict(input_data)
        y_1 = inputs.y_1
        y_2 = inputs.y_2
        return SellarSystemOutputs(
            obj=inputs.x_1**2 + inputs.z[1] + y_1**2 + np.exp(-y_2),
            c_1=3.16 - y_1**2,
            c_2=y_2 - 24.0,
        )
