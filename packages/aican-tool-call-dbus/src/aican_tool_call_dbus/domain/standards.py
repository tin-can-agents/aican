from typing import Final

from aican_tool_call.standards import Aim, Level, Standard, StandardOrder

from aican_tool_call_dbus.domain.actions import VALUE

MEDIA_PLAYER: Final = "media_player"
PLAYER: Final = Standard(
    prefix="org.mpris.MediaPlayer2.Player",
    domain=MEDIA_PLAYER,
    orders=(
        StandardOrder(
            intent="HassMediaPause", command="Pause", undoable=True, direct=True, level=None, aim=Aim.EVERY_ACTIVE
        ),
        StandardOrder(
            intent="HassMediaUnpause",
            command="Play",
            undoable=True,
            direct=True,
            level=None,
            aim=Aim.PAUSED_BY_THE_BRIDGE,
        ),
        StandardOrder(intent=None, command="PlayPause", undoable=True, direct=True, level=None, aim=Aim.NAMED),
        StandardOrder(
            intent="HassMediaNext", command="Next", undoable=True, direct=True, level=None, aim=Aim.LATEST_ACTIVE
        ),
        StandardOrder(
            intent="HassMediaPrevious",
            command="Previous",
            undoable=True,
            direct=True,
            level=None,
            aim=Aim.LATEST_ACTIVE,
        ),
        StandardOrder(
            intent="HassSetVolume",
            command="Volume.Set",
            undoable=True,
            direct=True,
            level=Level(slot="volume_level", scale=0.01, parameter=VALUE),
            aim=Aim.LATEST_ACTIVE,
        ),
        StandardOrder(intent="stop", command="Stop", undoable=False, direct=True, level=None, aim=Aim.NAMED),
    ),
)
ROOT: Final = Standard(
    prefix="org.mpris.MediaPlayer2",
    domain=MEDIA_PLAYER,
    orders=(StandardOrder(intent="quit", command="Quit", undoable=False, direct=False, level=None, aim=Aim.NAMED),),
)
STANDARDS: Final = (PLAYER, ROOT)
