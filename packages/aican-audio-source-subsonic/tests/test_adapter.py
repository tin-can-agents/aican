import json
import threading
import time
from collections.abc import Iterator
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import anyio
import pytest
from aican_audio_source.audio import AudioRefused
from aican_audio_source_subsonic.adapter import SubsonicAudioSourceAdapter
from aican_kernel.adapter import Context, Section
from aican_kernel.bus import Bus
from aican_kernel.events import Failed, Ready
from aican_testing.audio_source_conformance import AudioSourceConformance
from aican_testing.conformance import AdapterConformance, Settled, said_nothing

pytestmark = pytest.mark.anyio

UNREACHABLE: Section = {"url": "http://127.0.0.1:9", "user": "marc", "password": "sesame", "timeout": 1}


class TestSubsonicAudioSourceConforms(AudioSourceConformance, AdapterConformance):
    @pytest.fixture
    def audio_source_adapter(self) -> SubsonicAudioSourceAdapter:
        return SubsonicAudioSourceAdapter()

    @pytest.fixture
    def audio_source_section(self) -> Section:
        return UNREACHABLE

    @pytest.fixture
    def adapter(self, audio_source_adapter: SubsonicAudioSourceAdapter) -> SubsonicAudioSourceAdapter:
        return audio_source_adapter

    @pytest.fixture
    def section(self, audio_source_section: Section) -> Section:
        return audio_source_section

    @pytest.fixture
    def settled(self) -> Settled:
        return said_nothing


async def test_a_server_that_cannot_be_reached_is_published_as_a_failure_to_recover_from() -> None:
    bus = Bus(buffer=4)
    published = Context(brick="hold_music", clock=time.monotonic, publish=bus.publish, section=dict)
    async with (
        bus.subscribed(Failed) as failures,
        SubsonicAudioSourceAdapter().opened(UNREACHABLE, published) as source,
    ):
        assert source is not None
        assert isinstance(await anyio.to_thread.run_sync(source.tracks), AudioRefused)
        failed = await failures.receive()
    assert (failed.brick, failed.problem.category.value) == ("hold_music", "in trouble but recovering")


def test_it_says_the_server_and_the_user() -> None:
    assert SubsonicAudioSourceAdapter().location(UNREACHABLE) == "127.0.0.1, as marc"


def test_the_password_is_required() -> None:
    assert [problem.detail for problem in SubsonicAudioSourceAdapter().problems({"url": "http://x", "user": "u"})] == [
        "password"
    ]


def test_it_is_available_everywhere() -> None:
    assert SubsonicAudioSourceAdapter().available()


ANSWER = json.dumps(
    {"subsonic-response": {"status": "ok", "randomSongs": {"song": [{"id": "s1", "title": "So What"}]}}}
)


POLL = 0.005


@pytest.fixture
def served(tmp_path: Path) -> Iterator[Section]:
    answer = tmp_path / "rest" / "getRandomSongs"
    answer.parent.mkdir()
    _ = answer.write_text(ANSWER, encoding="utf-8")
    handler = partial(SimpleHTTPRequestHandler, directory=str(tmp_path))
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": POLL}, daemon=True)
        thread.start()
        yield {
            "url": f"http://127.0.0.1:{server.server_address[1]}",
            "user": "marc",
            "password": "sesame",
            "timeout": 1,
        }
        server.shutdown()


async def test_a_server_that_gives_songs_is_published_as_ready(served: Section) -> None:
    bus = Bus(buffer=4)
    published = Context(brick="hold_music", clock=time.monotonic, publish=bus.publish, section=dict)
    async with bus.subscribed(Ready) as readies, SubsonicAudioSourceAdapter().opened(served, published) as source:
        assert source is not None
        assert isinstance(await anyio.to_thread.run_sync(source.tracks), tuple)
        assert (await readies.receive()).brick == "hold_music"
