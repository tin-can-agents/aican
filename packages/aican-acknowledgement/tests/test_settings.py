from collections.abc import Mapping
from typing import cast

from aican_acknowledgement.settings import (
    DEFAULT_ADAPTER,
    DEFAULT_FALLBACK,
    HANDED,
    PROMPT,
    SCHEMA,
    SENTENCES,
    WARM_UP,
)


def properties() -> Mapping[str, Mapping[str, object]]:
    return cast("Mapping[str, Mapping[str, object]]", SCHEMA["properties"])


def test_every_key_shared_by_the_acknowledgements_has_a_description() -> None:
    assert [name for name, field in properties().items() if not field.get("description")] == []


def test_the_router_says_the_acknowledgements_and_is_the_fallback_by_default() -> None:
    assert (properties()["adapter"]["default"], properties()["fallback"]["default"]) == (
        DEFAULT_ADAPTER,
        DEFAULT_FALLBACK,
    )
    assert (DEFAULT_ADAPTER, DEFAULT_FALLBACK) == ("router", "router")


def test_each_adapter_keeps_its_own_settings_in_a_table_named_after_it() -> None:
    assert SCHEMA["additionalProperties"] == {
        "type": "object",
        "description": "The settings of one adapter, named after it, which only that adapter reads.",
    }


def test_the_bridge_hands_the_adapter_the_sentences_of_the_language_and_its_wording() -> None:
    assert {SENTENCES, PROMPT, WARM_UP} == HANDED
