from collections.abc import Mapping
from dataclasses import dataclass

import pytest
from aican_kernel.discovery import Unfit, Unknown

from aican.configuration.settings import VoiceActivitySettings
from aican.entrypoints.adapters import adapter_named, adapter_of, context_of, running_table, section_of, table_of


class Published(list[object]):
    async def __call__(self, event: object, /) -> None:
        self.append(event)


def settings_of(adapter: str, tables: dict[str, object] | None = None) -> VoiceActivitySettings:
    return VoiceActivitySettings.model_validate({"adapter": adapter, **(tables or {})})


@dataclass(slots=True, kw_only=True)
class Running:
    settings: VoiceActivitySettings


def read_before_and_after_a_reload() -> tuple[Mapping[str, object], Mapping[str, object]]:
    running = Running(settings=settings_of("silero"))
    reader = running_table(lambda: running.settings, "silero")
    before = reader()
    running.settings = settings_of("silero", {"silero": {"voice_probability": 0.6}})
    return before, reader()


def finding(_name: str, /) -> str | Unknown | Unfit:
    return "found"


def not_finding(name: str, /) -> str | Unknown | Unfit:
    return Unknown(name=name, known=())


def not_fitting(name: str, /) -> str | Unknown | Unfit:
    return Unfit(name=name, value="somewhere:Else")


def test_the_adapter_the_settings_name_is_the_one_found() -> None:
    assert adapter_of(finding, settings_of("silero"), "voice detector") == "found"


def test_an_adapter_that_is_not_installed_is_a_lookup_error() -> None:
    with pytest.raises(LookupError, match="the voice detector webrtc is not an installed adapter"):
        _ = adapter_of(not_finding, settings_of("webrtc"), "voice detector")


def test_an_adapter_that_does_not_fit_its_port_is_a_lookup_error() -> None:
    with pytest.raises(LookupError, match="the voice detector webrtc is not an installed adapter"):
        _ = adapter_of(not_fitting, settings_of("webrtc"), "voice detector")


def test_the_section_of_an_adapter_is_the_table_named_after_it() -> None:
    assert section_of(settings_of("silero", {"silero": {"voice_probability": 0.6}})) == {"voice_probability": 0.6}


def test_an_adapter_with_no_table_has_an_empty_section() -> None:
    assert section_of(settings_of("silero")) == {}


def test_an_adapter_is_found_by_its_name_alone() -> None:
    assert adapter_named(finding, "silero", "voice detector") == "found"


def test_the_table_of_any_adapter_is_read_by_its_name() -> None:
    assert table_of(settings_of("silero", {"other": {"key": 1}}), "other") == {"key": 1}


def test_the_context_names_its_brick_and_hands_over_the_publisher() -> None:
    published = Published()
    context = context_of("end_of_turn", published, dict)
    assert (context.brick, context.publish) == ("end_of_turn", published)


def test_the_context_reads_the_section_as_the_bridge_holds_it_when_asked() -> None:
    context = context_of("end_of_turn", Published(), lambda: {"silence": 0.8})
    assert context.section() == {"silence": 0.8}


def test_the_running_table_of_an_adapter_is_read_from_the_settings_held_now() -> None:
    assert read_before_and_after_a_reload() == ({}, {"voice_probability": 0.6})
