from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field

import anyio
import pytest
from aican_kernel.adapter import Context
from aican_kernel.bus import Bus
from aican_transport.capabilities import NO_CAPABILITIES, Capabilities
from aican_transport.ports import Outgoing, Transport
from aican_transport.received import (
    Frame,
    Overrun,
    Received,
    Speaker,
    SpeakerJoined,
    SpeakerLeft,
    Speaking,
    Stalled,
    TransmissionEnded,
    Underrun,
)

from aican.configuration.settings import TransportSettings
from aican.entrypoints.lifecycle import Draining, Switched, switched
from aican.entrypoints.transport import Exchange, Told, carried, carry, opened_transport, with_pauses, written

pytestmark = pytest.mark.anyio

TEN_MS = bytes(960)
MARC = Speaker(id="marc-hash", name="Marc")
STRANGER = Speaker(id="stranger-hash", name="Stranger")
PATIENCE = 30.0
NO_FRAME_PATIENCE = 0.01


def frame_of(speaker: Speaker) -> Frame:
    return Frame(pcm=TEN_MS, at=1.0, position=0, speaker=speaker)


@dataclass(frozen=True, slots=True, kw_only=True)
class FakeTransport:
    received: tuple[Received, ...]
    sent: list[bytes] = field(default_factory=list[bytes])

    @property
    def capabilities(self) -> Capabilities:
        return NO_CAPABILITIES

    async def carry(self, outgoing: Outgoing, /) -> AsyncGenerator[Received]:
        self.sent.append(outgoing(len(TEN_MS), 5.0))
        for each in self.received:
            yield each

    async def write(self, _text: str, /) -> bool:
        return False

    def discard(self) -> None:
        return None


def outgoing_audio(size: int, _due: float, /) -> bytes:
    return b"\x01" * size


@dataclass(frozen=True, slots=True)
class Delivered:
    frames: list[Frame] = field(default_factory=list[Frame])
    stalls: list[float] = field(default_factory=list[float])
    arrivals: list[str] = field(default_factory=list[str])
    departures: list[str] = field(default_factory=list[str])

    async def frame(self, frame: Frame) -> None:
        self.frames.append(frame)


MARC_ONLY = frozenset({MARC.id})


def told_to(delivery: Delivered) -> Told:
    return Told(
        frames=delivery.frame,
        stalled=delivery.stalls.append,
        arrived=delivery.arrivals.append,
        departed=delivery.departures.append,
    )


async def delivered(*received: Received, listened: frozenset[str] = MARC_ONLY) -> Delivered:
    delivery = Delivered()
    transport: Transport = FakeTransport(received=received)
    await carry(transport, outgoing_audio, told_to(delivery), listened, "mumble")
    return delivery


async def test_the_transport_sends_what_the_outgoing_audio_gives() -> None:
    transport = FakeTransport(received=())
    await carry(transport, outgoing_audio, told_to(Delivered()), MARC_ONLY, "mumble")
    assert transport.sent == [outgoing_audio(len(TEN_MS), 5.0)]


async def test_the_frames_of_the_people_listened_to_are_passed_on() -> None:
    assert (await delivered(frame_of(MARC))).frames == [frame_of(MARC)]


async def test_the_frames_of_the_others_are_not_passed_on() -> None:
    assert (await delivered(frame_of(STRANGER))).frames == []


async def test_everyone_is_listened_to_when_nobody_is_named() -> None:
    assert (await delivered(frame_of(STRANGER), listened=frozenset())).frames == [frame_of(STRANGER)]


async def test_listening_to_everyone_is_warned_at_start(caplog: pytest.LogCaptureFixture) -> None:
    _ = await delivered(listened=frozenset())
    assert "transport.mumble.listened is empty: the bridge listens to everyone on the transport" in caplog.text


async def test_listening_to_named_people_is_not_warned(caplog: pytest.LogCaptureFixture) -> None:
    _ = await delivered()
    assert caplog.text == ""


async def test_the_end_of_a_transmission_of_another_is_logged_with_who_it_was(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    _ = await delivered(TransmissionEnded(speaker=STRANGER))
    assert "ignored a transmission from 'Stranger', speaker stranger-hash" in caplog.text


async def test_the_end_of_a_transmission_of_the_speaker_is_not_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    _ = await delivered(TransmissionEnded(speaker=MARC))
    assert caplog.text == ""


async def test_a_stall_is_passed_on_with_its_wait() -> None:
    assert (await delivered(Stalled(waited=0.5))).stalls == [0.5]


async def test_a_stall_is_not_a_frame() -> None:
    assert (await delivered(Stalled(waited=0.5))).frames == []


async def test_people_speaking_pass_nothing_on() -> None:
    assert await delivered(Speaking(speaker=MARC)) == Delivered()


async def test_the_arrival_of_the_speaker_is_passed_on() -> None:
    assert (await delivered(SpeakerJoined(speaker=MARC))).arrivals == [MARC.id]


async def test_the_departure_of_the_speaker_is_passed_on() -> None:
    assert (await delivered(SpeakerLeft(speaker=MARC))).departures == [MARC.id]


async def test_the_coming_and_going_of_another_is_not_passed_on() -> None:
    assert await delivered(SpeakerJoined(speaker=STRANGER), SpeakerLeft(speaker=STRANGER)) == Delivered()


def test_an_exchange_nothing_is_plugged_in_sends_nothing() -> None:
    assert Exchange().sent(len(TEN_MS), 0.0) == b""


async def test_an_exchange_nothing_is_plugged_in_drops_what_it_hears() -> None:
    exchange, kept = Exchange(), Delivered()
    await exchange.heard(frame_of(MARC))
    exchange.waited(0.5)
    assert kept == Delivered()


async def test_an_exchange_carries_what_is_plugged_in() -> None:
    kept = Delivered()
    exchange = Exchange(outgoing=outgoing_audio, frames=kept.frame, stalled=kept.stalls.append)
    await exchange.heard(frame_of(MARC))
    exchange.waited(0.5)
    assert (kept.frames, kept.stalls, exchange.sent(4, 0.0)) == ([frame_of(MARC)], [0.5], outgoing_audio(4, 0.0))


async def test_an_overrun_is_logged_with_the_samples_dropped(caplog: pytest.LogCaptureFixture) -> None:
    _ = await delivered(Overrun(dropped=960))
    assert "the transport dropped 960 samples of audio: its queue was full" in caplog.text


async def test_an_underrun_is_logged_with_the_samples_missed(caplog: pytest.LogCaptureFixture) -> None:
    _ = await delivered(Underrun(missed=480))
    assert "the transport missed 480 samples of audio to send" in caplog.text


def context() -> Context:
    return Context(brick="transport", clock=lambda: 0.0, publish=Bus(buffer=1).publish)


def settings_of(adapter: str) -> TransportSettings:
    return TransportSettings.model_validate({"adapter": adapter, "loopback": {"real_time": False}})


async def test_the_transport_named_in_the_settings_is_opened_with_its_section() -> None:
    async with opened_transport(settings_of("loopback"), context()) as transport:
        assert transport.capabilities.exact_timing


def test_a_transport_no_package_registers_is_refused() -> None:
    with pytest.raises(LookupError, match="nothing"):
        _ = opened_transport(settings_of("nothing"), context())


async def paced(*frames: Frame, patience: float) -> list[Frame | None]:
    sent, received = anyio.create_memory_object_stream[Frame](10)
    async with received:
        async with sent:
            for frame in frames:
                sent.send_nowait(frame)
        return [tick async for tick in with_pauses(received, patience)]


async def test_frames_come_through_as_they_arrive() -> None:
    assert await paced(frame_of(MARC), patience=PATIENCE) == [frame_of(MARC)]


async def test_a_pause_comes_through_when_no_frame_arrives_in_time() -> None:
    sent, received = anyio.create_memory_object_stream[Frame](10)
    async with sent, received:
        ticks = with_pauses(received, NO_FRAME_PATIENCE)
        tick = await anext(ticks)
        await ticks.aclose()
    assert tick is None


DRAINING = Draining(port="transport", after=60.0)


@dataclass(frozen=True, slots=True, kw_only=True)
class Lingering:
    name: str
    log: list[str]

    @property
    def capabilities(self) -> Capabilities:
        return NO_CAPABILITIES

    async def carry(self, _outgoing: Outgoing, /) -> AsyncGenerator[Received]:
        self.log.append(f"carry {self.name}")
        try:
            await anyio.sleep_forever()
            for each in tuple[Received, ...]():
                yield each
        finally:
            self.log.append(f"stop {self.name}")

    async def write(self, text: str, /) -> bool:
        self.log.append(f"write {text} on {self.name}")
        return True

    def discard(self) -> None:
        return None


@asynccontextmanager
async def opened(transport: Lingering) -> AsyncGenerator[Transport]:
    try:
        yield transport
    finally:
        transport.log.append(f"close {transport.name}")


def of(log: list[str], name: str) -> list[str]:
    return [entry for entry in log if entry.endswith(name)]


async def carried_through(transports: Switched[Transport], *, task_status: anyio.abc.TaskStatus[None]) -> None:
    async with anyio.create_task_group() as tasks:
        _ = tasks.start_soon(carried, transports, outgoing_audio, told_to(Delivered()), MARC_ONLY, "mumble")
        await anyio.wait_all_tasks_blocked()
        task_status.started()


async def carried_then_replaced(log: list[str]) -> None:
    async with (
        switched(opened(Lingering(name="first", log=log)), DRAINING) as transports,
        anyio.create_task_group() as tasks,
    ):
        await tasks.start(carried_through, transports)
        await transports.switch(opened(Lingering(name="second", log=log)))
        await anyio.wait_all_tasks_blocked()
        tasks.cancel_scope.cancel()


async def test_the_transport_in_place_is_carried() -> None:
    log: list[str] = []
    async with (
        switched(opened(Lingering(name="first", log=log)), DRAINING) as transports,
        anyio.create_task_group() as tasks,
    ):
        await tasks.start(carried_through, transports)
        tasks.cancel_scope.cancel()
    assert log == ["carry first", "stop first", "close first"]


async def test_the_transport_that_takes_the_place_is_carried() -> None:
    log: list[str] = []
    await carried_then_replaced(log)
    assert of(log, "second") == ["carry second", "stop second", "close second"]


async def test_a_transport_replaced_stops_being_carried_before_it_is_closed() -> None:
    log: list[str] = []
    await carried_then_replaced(log)
    assert of(log, "first") == ["carry first", "stop first", "close first"]


async def test_a_text_is_written_on_the_transport_in_place() -> None:
    log: list[str] = []
    async with switched(opened(Lingering(name="first", log=log)), DRAINING) as transports:
        await transports.switch(opened(Lingering(name="second", log=log)))
        _ = await written(transports, "voice lost")
    assert "write voice lost on second" in log
