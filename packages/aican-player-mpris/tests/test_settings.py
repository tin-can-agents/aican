import pytest
from aican_player_mpris.settings import MprisSettings


def test_a_player_has_ten_seconds_to_start_a_track_by_default() -> None:
    assert MprisSettings.model_validate({"name": "vlc"}).patience == 10.0


@pytest.mark.parametrize("name", ["vlc", "vlc.instance7389", "Spot_1-x"])
def test_a_name_of_the_bus_is_accepted(name: str) -> None:
    assert MprisSettings.model_validate({"name": name}).name == name


@pytest.mark.parametrize("name", ["", "7up", "a b", "vlc'"])
def test_a_name_the_bus_would_refuse_is_refused(name: str) -> None:
    with pytest.raises(ValueError, match="name"):
        _ = MprisSettings.model_validate({"name": name})
