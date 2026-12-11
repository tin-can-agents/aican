from typing import Final

from aican_tool_call.standards import Aim, Level, RestoredFrom, Standard, StandardOrder, UndoneBy

from aican_tool_call_dbus.domain.actions import VALUE

MEDIA_PLAYER: Final = "media_player"
PLAYER: Final = Standard(
    prefix="org.mpris.MediaPlayer2.Player",
    domain=MEDIA_PLAYER,
    orders=(
        StandardOrder(
            intent="HassMediaPause",
            command="Pause",
            undoing=UndoneBy(command="Play"),
            direct=True,
            level=None,
            aim=Aim.EVERY_ACTIVE,
        ),
        StandardOrder(
            intent="HassMediaUnpause",
            command="Play",
            undoing=UndoneBy(command="Pause"),
            direct=True,
            level=None,
            aim=Aim.PAUSED_BY_THE_BRIDGE,
        ),
        StandardOrder(
            intent=None,
            command="PlayPause",
            undoing=UndoneBy(command="PlayPause"),
            direct=True,
            level=None,
            aim=Aim.NAMED,
        ),
        StandardOrder(
            intent="HassMediaNext",
            command="Next",
            undoing=UndoneBy(command="Previous"),
            direct=True,
            level=None,
            aim=Aim.LATEST_ACTIVE,
        ),
        StandardOrder(
            intent="HassMediaPrevious",
            command="Previous",
            undoing=UndoneBy(command="Next"),
            direct=True,
            level=None,
            aim=Aim.LATEST_ACTIVE,
        ),
        StandardOrder(
            intent="HassSetVolume",
            command="Volume.Set",
            undoing=RestoredFrom(command="Volume.Get", parameter=VALUE),
            direct=True,
            level=Level(slot="volume_level", scale=0.01, parameter=VALUE),
            aim=Aim.LATEST_ACTIVE,
        ),
        StandardOrder(intent="stop", command="Stop", undoing=None, direct=True, level=None, aim=Aim.NAMED),
    ),
)
ROOT: Final = Standard(
    prefix="org.mpris.MediaPlayer2",
    domain=MEDIA_PLAYER,
    orders=(StandardOrder(intent="quit", command="Quit", undoing=None, direct=False, level=None, aim=Aim.NAMED),),
)
STANDARDS: Final = (PLAYER, ROOT)
