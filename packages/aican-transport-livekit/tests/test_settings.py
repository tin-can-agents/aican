import pytest
from aican_transport_livekit.settings import LiveKitSettings
from pydantic import ValidationError

URL = "wss://livekit.example.org"


def test_only_the_address_of_the_server_is_required() -> None:
    assert LiveKitSettings.model_validate({"url": URL}).model_dump() == {
        "url": URL,
        "room": "aican",
        "identity": "aican",
        "queue_size_ms": 60,
    }


@pytest.mark.parametrize("queue", [20, 40, 60, 100, 200])
def test_a_queue_lasts_a_whole_number_of_ten_milliseconds(queue: int) -> None:
    assert LiveKitSettings.model_validate({"url": URL, "queue_size_ms": queue}).queue_size_ms == queue


@pytest.mark.parametrize(
    "wrong",
    [
        {"url": "ws://livekit.example.org"},
        {"url": "https://livekit.example.org"},
        {"url": "wss://"},
        {"url": URL, "queue_size_ms": 0},
        {"url": URL, "queue_size_ms": 10},
        {"url": URL, "queue_size_ms": 25},
        {"url": URL, "room": ""},
        {"url": URL, "identity": ""},
        {"url": URL, "encrypted": False},
    ],
)
def test_a_wrong_setting_is_refused(wrong: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        _ = LiveKitSettings.model_validate(wrong)
