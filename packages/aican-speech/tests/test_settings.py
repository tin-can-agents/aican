from collections.abc import Mapping
from typing import cast

from aican_speech.settings import (
    CACHE_DIRECTORY,
    DEFAULT_ADAPTER,
    GAIN,
    HANDED,
    LANGUAGE_VOICE,
    POST_PROCESSING,
    PROBE_SENTENCE,
    SCHEMA,
)


def properties() -> Mapping[str, Mapping[str, object]]:
    return cast("Mapping[str, Mapping[str, object]]", SCHEMA["properties"])


def test_every_key_shared_by_the_speeches_has_a_description() -> None:
    assert [name for name, field in properties().items() if not field.get("description")] == []


def test_the_keys_shared_by_the_speeches_are_fixed_by_the_contract() -> None:
    assert sorted(properties()) == sorted(["adapter", GAIN, CACHE_DIRECTORY])


def test_the_adapter_and_the_gain_have_their_defaults() -> None:
    assert (properties()["adapter"]["default"], properties()[GAIN]["default"]) == (DEFAULT_ADAPTER, 1.0)


def test_each_adapter_keeps_its_own_settings_in_a_table_named_after_it() -> None:
    assert SCHEMA["additionalProperties"] == {
        "type": "object",
        "description": "The settings of one adapter, named after it, which only that adapter reads.",
    }


def test_the_bridge_hands_the_adapter_the_shared_keys_and_what_it_still_reads_of_the_core() -> None:
    assert {GAIN, CACHE_DIRECTORY, LANGUAGE_VOICE, POST_PROCESSING, PROBE_SENTENCE} == HANDED
