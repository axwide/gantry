"""GEMSEO's reference SSBJ physics, one entry per discipline in sobieski.toml.

The TOML mirrors the variable names of GEMSEO's own Sobieski disciplines, so
each entry runs the matching GEMSEO discipline on the generated
``<Name>Inputs`` and returns its outputs. ``fill_in.py`` wires them into the
scaffolded stubs through ``COMPUTE``.
"""

from gemseo.problem.mdo.sobieski.discipline import (
    SobieskiAerodynamics,
    SobieskiMission,
    SobieskiPropulsion,
    SobieskiStructure,
)


def _wrap(discipline):
    def compute(inputs):
        data = discipline.execute(vars(inputs))
        return {name: data[name] for name in discipline.io.output_grammar.names}

    return compute


COMPUTE = {
    "Aerodynamics": _wrap(SobieskiAerodynamics()),
    "Mission": _wrap(SobieskiMission()),
    "Propulsion": _wrap(SobieskiPropulsion()),
    "Structure": _wrap(SobieskiStructure()),
}
