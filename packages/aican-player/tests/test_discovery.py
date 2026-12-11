from aican_kernel.discovery import Unknown
from aican_player.discovery import GROUP, player_adapter, player_names


def test_the_players_are_registered_in_their_own_entry_point_group() -> None:
    assert GROUP == "aican.players"


def test_a_player_no_package_registers_is_unknown() -> None:
    assert isinstance(player_adapter("no-such-player"), Unknown)


def test_the_names_registered_are_listed_in_order() -> None:
    assert list(player_names()) == sorted(player_names())
