import pytest
from aican_transport_livekit.settings import LiveKitSettings
from pydantic import SecretStr, ValidationError

URL = "wss://livekit.example.org"
OPAQUE = "0123456789abcdef0123456789abcdef"
REQUIRED: dict[str, object] = {"url": URL, "api_key": "aican", "api_secret": OPAQUE}


def test_only_the_server_and_its_key_pair_are_required() -> None:
    assert LiveKitSettings.model_validate(REQUIRED).model_dump() == {
        "url": URL,
        "api_key": "aican",
        "api_secret": SecretStr(OPAQUE),
        "room": "aican",
        "identity": "aican",
        "queue_size_ms": 60,
    }


@pytest.mark.parametrize("queue", [20, 40, 60, 100, 200])
def test_a_queue_lasts_a_whole_number_of_ten_milliseconds(queue: int) -> None:
    assert LiveKitSettings.model_validate({**REQUIRED, "queue_size_ms": queue}).queue_size_ms == queue


@pytest.mark.parametrize(
    "wrong",
    [
        {"url": "ws://livekit.example.org"},
        {"url": "https://livekit.example.org"},
        {"url": "wss://"},
        {"queue_size_ms": 0},
        {"queue_size_ms": 10},
        {"queue_size_ms": 25},
        {"room": ""},
        {"identity": ""},
        {"api_key": ""},
        {"api_secret": OPAQUE[1:]},
        {"encrypted": False},
    ],
)
def test_a_wrong_setting_is_refused(wrong: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        _ = LiveKitSettings.model_validate({**REQUIRED, **wrong})
