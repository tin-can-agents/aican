from aican_tool_call.standards import Aim, Level, RestoredFrom, StandardOrder, UndoneBy
from aican_tool_call_dbus.domain.standards import STANDARDS


def orders() -> dict[str, StandardOrder]:
    return {f"{standard.prefix}.{order.command}": order for standard in STANDARDS for order in standard.orders}


def test_the_standards_are_those_of_mpris() -> None:
    assert [(standard.prefix, standard.domain) for standard in STANDARDS] == [
        ("org.mpris.MediaPlayer2.Player", "media_player"),
        ("org.mpris.MediaPlayer2", "media_player"),
    ]


def test_each_intent_runs_one_command() -> None:
    assert {order.intent: command for command, order in orders().items() if order.intent} == {
        "HassMediaPause": "org.mpris.MediaPlayer2.Player.Pause",
        "HassMediaUnpause": "org.mpris.MediaPlayer2.Player.Play",
        "HassMediaNext": "org.mpris.MediaPlayer2.Player.Next",
        "HassMediaPrevious": "org.mpris.MediaPlayer2.Player.Previous",
        "HassSetVolume": "org.mpris.MediaPlayer2.Player.Volume.Set",
        "stop": "org.mpris.MediaPlayer2.Player.Stop",
        "quit": "org.mpris.MediaPlayer2.Quit",
    }


def test_playing_or_pausing_has_no_intent() -> None:
    assert orders()["org.mpris.MediaPlayer2.Player.PlayPause"].intent is None


def test_every_command_but_quitting_runs_without_the_assistant_by_default() -> None:
    assert [name for name, order in orders().items() if not order.direct] == ["org.mpris.MediaPlayer2.Quit"]


def test_the_standard_says_how_each_order_is_undone() -> None:
    assert {name.removeprefix("org.mpris.MediaPlayer2."): order.undoing for name, order in orders().items()} == {
        "Player.Pause": UndoneBy(command="Play"),
        "Player.Play": UndoneBy(command="Pause"),
        "Player.PlayPause": UndoneBy(command="PlayPause"),
        "Player.Next": UndoneBy(command="Previous"),
        "Player.Previous": UndoneBy(command="Next"),
        "Player.Volume.Set": RestoredFrom(command="Volume.Get", parameter="value"),
        "Player.Stop": None,
        "Quit": None,
    }


def test_the_volume_is_heard_in_percent_and_written_as_a_fraction() -> None:
    assert {name: order.level for name, order in orders().items() if order.level} == {
        "org.mpris.MediaPlayer2.Player.Volume.Set": Level(slot="volume_level", scale=0.01, parameter="value")
    }


def test_each_order_says_whom_it_reaches() -> None:
    assert {name.removeprefix("org.mpris.MediaPlayer2."): order.aim for name, order in orders().items()} == {
        "Player.Pause": Aim.EVERY_ACTIVE,
        "Player.Play": Aim.PAUSED_BY_THE_BRIDGE,
        "Player.PlayPause": Aim.NAMED,
        "Player.Next": Aim.LATEST_ACTIVE,
        "Player.Previous": Aim.LATEST_ACTIVE,
        "Player.Volume.Set": Aim.LATEST_ACTIVE,
        "Player.Stop": Aim.NAMED,
        "Quit": Aim.NAMED,
    }
