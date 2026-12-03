from gemseo.problem.mdo.sobieski.discipline import SobieskiMission
from gemseo.util.typing import StrKeyMapping
from lib.Mission_base import MissionBase
from lib.Mission_io import MissionOutputs


class Mission(MissionBase):
    def __init__(self) -> None:
        super().__init__()
        self._sobieski = SobieskiMission()

    def _run(self, input_data: StrKeyMapping) -> StrKeyMapping:
        # GEMSEO's reference SSBJ physics; the TOML mirrors its variable names.
        out = self._sobieski.execute(input_data)
        return MissionOutputs(
            y_4=out["y_4"],
        )
