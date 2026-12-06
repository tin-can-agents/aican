from pathlib import Path
from typing import Final, cast, override

import anyio
import pytest
from aican_kernel.adapter import Section
from aican_kernel.events import Event, Failed, Starting, Stopped
from aican_kernel.problems import Category
from aican_speech.discovery import speech_adapter
from aican_speech_openai.adapter import OpenAISpeechAdapter
from aican_testing.speech_conformance import SpeechConformance, Told, context

pytestmark = pytest.mark.anyio

COMPRESSOR: Final[dict[str, object]] = {
    "enabled": True,
    "threshold": -20.0,
    "ratio": 3.0,
    "attack": 10.0,
    "release": 150.0,
    "makeup": 4.0,
}
POST_PROCESSING: Final[dict[str, object]] = {"adapter": "ffmpeg", "speed": 1.2, "compressor": COMPRESSOR}
HANDED: Final[Section] = {
    "gain": 1.0,
    "cache_directory": "/nonexistent/cache",
    "language_voice": "fr_female",
    "post_processing": POST_PROCESSING,
}
UNREACHABLE: Final[Section] = {
    "url": "http://127.0.0.1:9",
    "connect_timeout": 0.1,
    "first_audio_timeout": 1.0,
    "timeout": 1.0,
    **HANDED,
}


class TestTheOpenAISpeechConforms(SpeechConformance):
    @pytest.fixture
    def speech_adapter(self) -> OpenAISpeechAdapter:
        return OpenAISpeechAdapter()

    @pytest.fixture
    def speech_section(self) -> Section:
        return UNREACHABLE


def test_the_adapter_is_found_by_the_name_openai_in_its_group() -> None:
    assert isinstance(speech_adapter("openai"), OpenAISpeechAdapter)


def test_the_adapter_can_always_run() -> None:
    assert OpenAISpeechAdapter().available()


def test_the_schema_is_the_one_of_its_own_settings() -> None:
    assert sorted(cast("dict[str, object]", OpenAISpeechAdapter().schema["properties"])) == [
        "connect_timeout",
        "first_audio_timeout",
        "health",
        "model",
        "timeout",
        "url",
        "voice",
    ]


def test_an_empty_table_raises_no_problem() -> None:
    assert OpenAISpeechAdapter().problems({}) == []


def test_the_keys_the_bridge_hands_over_are_not_checked_as_the_adapters_own() -> None:
    assert OpenAISpeechAdapter().problems({**HANDED}) == []


def test_a_connect_timeout_above_the_timeout_is_a_problem_naming_nothing_else() -> None:
    problems = OpenAISpeechAdapter().problems({"timeout": 1.0, "connect_timeout": 2.0})
    assert [(each.category, each.message) for each in problems] == [
        (Category.COULD_NOT_START, "Value error, connect_timeout must not exceed timeout")
    ]


def test_a_first_audio_timeout_above_the_timeout_is_a_problem() -> None:
    problems = OpenAISpeechAdapter().problems({"timeout": 1.0, "first_audio_timeout": 2.0, "connect_timeout": 0.5})
    assert [each.message for each in problems] == ["Value error, first_audio_timeout must not exceed timeout"]


def test_a_url_that_is_not_http_is_a_problem_naming_its_key() -> None:
    problems = OpenAISpeechAdapter().problems({"url": "ftp://speech"})
    assert [each.detail for each in problems] == ["url"]


def test_an_unknown_key_is_a_problem_naming_it() -> None:
    assert [each.detail for each in OpenAISpeechAdapter().problems({"colour": "red"})] == ["colour"]


def test_a_timeout_written_as_a_whole_number_is_accepted() -> None:
    assert OpenAISpeechAdapter().problems({"timeout": 30, "connect_timeout": 2}) == []


async def test_the_voice_of_the_language_is_the_default_voice() -> None:
    async with OpenAISpeechAdapter().opened(UNREACHABLE, context(Told())) as speech:
        assert speech.attributes["aican.speech.voice"] == "fr_female"


async def test_the_voice_of_the_settings_wins_over_the_voice_of_the_language() -> None:
    async with OpenAISpeechAdapter().opened({**UNREACHABLE, "voice": "en_male"}, context(Told())) as speech:
        assert speech.attributes["aican.speech.voice"] == "en_male"


async def test_a_gain_the_bridge_hands_over_changes_the_fingerprint() -> None:
    async with (
        OpenAISpeechAdapter().opened(UNREACHABLE, context(Told())) as speech,
        OpenAISpeechAdapter().opened({**UNREACHABLE, "gain": 2.0}, context(Told())) as louder,
    ):
        assert speech.fingerprint != louder.fingerprint


async def test_the_post_processing_the_bridge_hands_over_changes_the_fingerprint() -> None:
    faster = {**POST_PROCESSING, "speed": 1.5}
    async with (
        OpenAISpeechAdapter().opened(UNREACHABLE, context(Told())) as speech,
        OpenAISpeechAdapter().opened({**UNREACHABLE, "post_processing": faster}, context(Told())) as other,
    ):
        assert speech.fingerprint != other.fingerprint


async def test_a_compressor_that_is_off_leaves_the_fingerprint_without_it() -> None:
    off = {**POST_PROCESSING, "compressor": {**COMPRESSOR, "enabled": False}}
    async with OpenAISpeechAdapter().opened({**UNREACHABLE, "post_processing": off}, context(Told())) as speech:
        assert "acompressor" not in speech.fingerprint


async def test_the_cache_is_kept_under_the_directory_the_bridge_hands_over(tmp_path: Path) -> None:
    section = {**UNREACHABLE, "cache_directory": str(tmp_path)}
    async with OpenAISpeechAdapter().opened(section, context(Told())) as speech:
        assert await speech.cache("announcements").stored("Hello.") is None


class UntilFailed(Told):
    def __init__(self) -> None:
        super().__init__()
        self.failed: anyio.Event = anyio.Event()

    @override
    async def __call__(self, event: Event, /) -> None:
        await super().__call__(event)
        if isinstance(event, Failed):
            self.failed.set()


async def test_an_adapter_whose_server_does_not_answer_says_it_is_in_trouble_while_opening() -> None:
    told = UntilFailed()
    async with OpenAISpeechAdapter().opened(UNREACHABLE, context(told)):
        with anyio.fail_after(5.0):
            await told.failed.wait()
    assert told.events[0] == Starting(brick="speech")
    assert told.events[-1] == Stopped(brick="speech")
