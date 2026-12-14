"""Sellar's equations, one function per discipline in sellar_suite.toml.

Each takes the discipline's generated ``<Name>Inputs`` and returns its outputs
by name. ``fill_in.py`` wires them into the scaffolded stubs through
``COMPUTE``.
"""

import numpy as np


def sellar1(inputs):
    z = inputs.z
    y_1 = np.sqrt(np.maximum(0.0, z[0] ** 2 + z[1] + inputs.x_1 - 0.2 * inputs.y_2))
    return {"y_1": y_1}


def sellar2(inputs):
    z = inputs.z
    return {"y_2": np.abs(inputs.y_1) + z[0] + z[1]}


def sellar_system(inputs):
    y_1 = inputs.y_1
    y_2 = inputs.y_2
    return {
        "obj": inputs.x_1**2 + inputs.z[1] + y_1**2 + np.exp(-y_2),
        "c_1": 3.16 - y_1**2,
        "c_2": y_2 - 24.0,
    }


COMPUTE = {"Sellar1": sellar1, "Sellar2": sellar2, "SellarSystem": sellar_system}
