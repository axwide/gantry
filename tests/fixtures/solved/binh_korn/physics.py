"""Binh and Korn's functions, one function per discipline in binh_korn.toml.

Each takes the discipline's generated ``<Name>Inputs`` and returns its outputs
by name. ``fill_in.py`` wires them into the scaffolded stubs through
``COMPUTE``.
"""


def objectives(inputs):
    x, y = inputs.x, inputs.y
    return {"f1": 4.0 * x**2 + 4.0 * y**2, "f2": (x - 5.0) ** 2 + (y - 5.0) ** 2}


def constraints(inputs):
    x, y = inputs.x, inputs.y
    return {"g1": (x - 5.0) ** 2 + y**2, "g2": (x - 8.0) ** 2 + (y + 3.0) ** 2}


COMPUTE = {"Objectives": objectives, "Constraints": constraints}
