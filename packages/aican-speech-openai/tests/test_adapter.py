from pathlib import Path
from typing import Final, cast, override

import anyio
import pytest
from aican_kernel.adapter import Section
from aican_kernel.events import Event, Failed, Starting, Stopped
from aican_kernel.problems import Category
from aican_speech.discovery import speech_adapter
from aican_speech_openai.adapter import OpenAISpeechAdapter
from aican_speech_openai.implementation.process.local_server import LocalServer
from aican_speech_openai.settings import OpenAISettings
from aican_testing.conformance import AdapterConformance, Settled, said_its_first_word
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
    "probe_sentence": "I have lost my voice.",
    "post_processing": POST_PROCESSING,
}
UNREACHABLE: Final[Section] = {
    "url": "http://127.0.0.1:9",
    "connect_timeout": 0.1,
    "first_audio_timeout": 1.0,
    "timeout": 1.0,
    **HANDED,
}


class TestTheOpenAISpeechConforms(SpeechConformance, AdapterConformance):
    @pytest.fixture
    def speech_adapter(self) -> OpenAISpeechAdapter:
        return OpenAISpeechAdapter()

    @pytest.fixture
    def speech_section(self) -> Section:
        return UNREACHABLE

    @pytest.fixture
    def adapter(self, speech_adapter: OpenAISpeechAdapter) -> OpenAISpeechAdapter:
        return speech_adapter

    @pytest.fixture
    def settled(self) -> Settled:
        return said_its_first_word

    @pytest.fixture
    def section(self, speech_section: Section) -> Section:
        return speech_section


def test_the_adapter_is_found_by_the_name_openai_in_its_group() -> None:
    assert isinstance(speech_adapter("openai"), OpenAISpeechAdapter)


def test_the_adapter_can_always_run() -> None:
    assert OpenAISpeechAdapter().available()


def test_the_schema_is_the_one_of_its_own_settings() -> None:
    assert sorted(cast("dict[str, object]", OpenAISpeechAdapter().schema["properties"])) == [
        "connect_timeout",
        "first_audio_timeout",
        "health",
        "launch",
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
    assert not any(isinstance(event, Starting | Stopped) for event in told.events)


LOCAL_AND_UNANSWERED: Final[Section] = {**UNREACHABLE, "url": "http://127.0.0.1:8123", "health": ""}


class Recorded(LocalServer):
    def __init__(self, reason: str | None = None) -> None:
        super().__init__(Path("/nonexistent/server.sh"))
        self.reason: str | None = reason
        self.asked: list[str] = []
        self.started: anyio.Event = anyio.Event()

    @override
    async def start(self) -> str | None:
        self.asked.append("start")
        self.started.set()
        return self.reason

    @override
    async def _run(self, *arguments: str) -> str | None:
        self.asked.append(arguments[0])
        return None


@pytest.mark.parametrize(
    ("table", "launches"),
    [
        ({}, True),
        ({"launch": False}, False),
        ({"launch": "false"}, False),
        ({"url": "http://speech:8123"}, False),
        ({"url": "http://127.0.0.1:9"}, False),
    ],
)
def test_only_a_server_at_the_address_here_is_launched(table: dict[str, object], *, launches: bool) -> None:
    assert OpenAISettings.model_validate(table).launches is launches


def test_asking_to_launch_a_server_elsewhere_is_a_problem() -> None:
    problems = OpenAISpeechAdapter().problems({"url": "http://speech:8123", "launch": True})
    assert [each.message for each in problems] == ["Value error, launch needs a url on this machine at port 8123"]


async def test_a_local_server_is_started_on_opening_and_released_on_leaving() -> None:
    local = Recorded()
    async with OpenAISpeechAdapter(local=local).opened(LOCAL_AND_UNANSWERED, context(Told())):
        with anyio.fail_after(5.0):
            await local.started.wait()
    assert local.asked == ["start", "release"]


async def test_a_server_run_apart_is_neither_started_nor_released() -> None:
    local = Recorded()
    section = {**LOCAL_AND_UNANSWERED, "launch": False}
    async with OpenAISpeechAdapter(local=local).opened(section, context(Told())):
        await anyio.wait_all_tasks_blocked()
    assert local.asked == []


async def test_a_server_that_cannot_start_is_said_on_the_bus() -> None:
    told = UntilFailed()
    async with OpenAISpeechAdapter(local=Recorded("not installed")).opened(LOCAL_AND_UNANSWERED, context(told)):
        with anyio.fail_after(5.0):
            await told.failed.wait()
    failures = [event.problem for event in told.events if isinstance(event, Failed)]
    assert (failures[0].category, failures[0].detail) == (Category.COULD_NOT_START, "not installed")


async def test_a_server_that_already_answers_is_not_started(monkeypatch: pytest.MonkeyPatch) -> None:
    probed = anyio.Event()

    async def answers(*_asked: object) -> bool:
        probed.set()
        return True

    monkeypatch.setattr("aican_speech_openai.adapter.health_answers", answers)
    local = Recorded()
    section = {**LOCAL_AND_UNANSWERED, "health": "/health"}
    async with OpenAISpeechAdapter(local=local).opened(section, context(Told())):
        await probed.wait()
    assert local.asked == ["release"]
