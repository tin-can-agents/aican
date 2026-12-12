from pathlib import Path

import pytest
from aican_transport_livekit.settings import LiveKitSettings, phones_path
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
        "phones": None,
        "signing_key": None,
        "listened": frozenset(),
        "reference_delay": 0.5,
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


def test_the_file_of_the_phones_is_the_one_of_the_section() -> None:
    assert phones_path({"transport": {**REQUIRED, "phones": "/state/phones.json"}}) == Path("/state/phones.json")


def test_the_file_of_the_phones_is_found_from_the_home() -> None:
    assert phones_path({"transport": {**REQUIRED, "phones": "~/phones.json"}}) == Path.home() / "phones.json"


@pytest.mark.parametrize("sections", [{}, {"transport": {}}, {"transport": REQUIRED}])
def test_the_file_of_the_phones_is_the_bridges_own_when_nothing_names_it(
    sections: dict[str, dict[str, object]],
) -> None:
    assert phones_path(sections) is None


def test_the_people_listened_to_are_read_from_the_table() -> None:
    assert LiveKitSettings.model_validate({**REQUIRED, "listened": ["phone"]}).listened == frozenset({"phone"})
