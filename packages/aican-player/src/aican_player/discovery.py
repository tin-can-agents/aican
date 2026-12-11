from typing import Final

from aican_kernel.discovery import Unfit, Unknown, found, installed_entry_points

from aican_player.ports import PlayerAdapter

GROUP: Final = "aican.players"


def player_adapter(name: str, /) -> PlayerAdapter | Unknown | Unfit:
    return found(installed_entry_points().select(group=GROUP), name, PlayerAdapter)


def player_names() -> tuple[str, ...]:
    return tuple(sorted(installed_entry_points().select(group=GROUP).names))
