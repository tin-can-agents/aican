from pathlib import Path

import pytest
from aican_assistant.ports import Listen, Listened, ListeningOrder

from aican.entrypoints.speaking.background import Music
from aican.entrypoints.speaking.effects import HOLD_MUSIC
from aican.entrypoints.speaking.listening import NOTHING_STARTED, ListeningDesk, controlled, listened
from aican.features.speaking.abilities.background.domain.reading import Mode, Reading
from tests.entrypoints.conftest import Wire

pytestmark = pytest.mark.anyio

JAZZ = ("a.wav", "b.wav")


def asked(name: str = "", *, shuffled: bool | None = None, repeat: bool | None = None) -> Listen:
    return Listen(name=name, shuffled=shuffled, repeat=repeat)


def library(directory: Path, *folders: str, files: tuple[str, ...] = JAZZ) -> dict[str, object]:
    for folder in folders:
        (directory / folder).mkdir(parents=True)
        for name in files:
            (directory / folder / name).touch()
    return {"adapter": "folder", "folder": {"directories": [str(directory)]}}


def read(music: Music) -> Reading | None:
    reader = music.background.listened
    return None if reader is None else reader.reading


async def test_what_the_user_names_is_listened_to(wire: Wire, tmp_path: Path) -> None:
    async with wire(listening=library(tmp_path, "jazz", "rock")) as wired:
        told = await listened(wired.pipeline.audio_out.music, asked("jazz"))
        assert told == Listened(text="listening to a.wav; b.wav", refused=False)


async def test_a_listening_is_read_in_order_once_by_default(wire: Wire, tmp_path: Path) -> None:
    async with wire(listening=library(tmp_path, "jazz")) as wired:
        music = wired.pipeline.audio_out.music
        _ = await listened(music, asked())
        assert read(music) == Reading(mode=Mode.IN_ORDER, repeat=False)


async def test_a_listening_is_shuffled_and_repeated_when_asked(wire: Wire, tmp_path: Path) -> None:
    async with wire(listening=library(tmp_path, "jazz")) as wired:
        music = wired.pipeline.audio_out.music
        _ = await listened(music, asked(shuffled=True, repeat=True))
        assert read(music) == Reading(mode=Mode.SHUFFLED, repeat=True)


async def test_a_listening_is_read_in_order_when_asked(wire: Wire, tmp_path: Path) -> None:
    async with wire(listening={**library(tmp_path, "jazz"), "mode": "shuffled"}) as wired:
        music = wired.pipeline.audio_out.music
        _ = await listened(music, asked(shuffled=False))
        assert read(music) == Reading(mode=Mode.IN_ORDER, repeat=False)


async def test_a_listening_without_a_source_of_its_own_is_that_of_the_hold_music(wire: Wire, tmp_path: Path) -> None:
    async with wire(hold_music=library(tmp_path, "jazz")) as wired:
        assert not (await listened(wired.pipeline.audio_out.music, asked("jazz"))).refused


async def test_a_name_that_nothing_bears_is_refused(wire: Wire, tmp_path: Path) -> None:
    async with wire(listening=library(tmp_path, "jazz")) as wired:
        told = await listened(wired.pipeline.audio_out.music, asked("rock"))
        assert told == Listened(text="nothing is named rock", refused=True)


async def test_no_source_at_all_is_refused(wire: Wire) -> None:
    async with wire() as wired:
        told = await listened(wired.pipeline.audio_out.music, asked())
        assert told == Listened(text="no audio source is set", refused=True)


async def test_a_name_that_several_bear_is_asked_again(wire: Wire, tmp_path: Path) -> None:
    async with wire(listening=library(tmp_path, "x/live", "y/live")) as wired:
        told = await listened(wired.pipeline.audio_out.music, asked("live"))
        assert told == Listened(text="several are named so: x/live, y/live. Ask the user which one.", refused=True)


async def test_only_the_first_tracks_are_told(wire: Wire, tmp_path: Path) -> None:
    files = tuple(f"{number:02}.wav" for number in range(13))
    async with wire(listening=library(tmp_path, "jazz", files=files)) as wired:
        told = await listened(wired.pipeline.audio_out.music, asked())
        assert told.text.endswith("08.wav; 09.wav; and 3 more")


async def ordered(wire: Wire, tmp_path: Path, *orders: ListeningOrder) -> list[Listened]:
    async with wire(listening=library(tmp_path, "jazz")) as wired:
        music = wired.pipeline.audio_out.music
        _ = await listened(music, asked())
        return [await controlled(music, order) for order in orders]


@pytest.mark.parametrize(
    ("orders", "text"),
    [
        ((ListeningOrder.PAUSE,), "paused"),
        ((ListeningOrder.PAUSE, ListeningOrder.RESUME), "resumed"),
        ((ListeningOrder.STOP,), "stopped"),
        ((ListeningOrder.STOP, ListeningOrder.RESUME), "resumed"),
        ((ListeningOrder.SHUFFLE,), "listening: shuffled, once"),
        ((ListeningOrder.SHUFFLE, ListeningOrder.IN_ORDER), "listening: in_order, once"),
        ((ListeningOrder.REPEAT,), "listening: in_order, repeated"),
        ((ListeningOrder.REPEAT, ListeningOrder.ONCE), "listening: in_order, once"),
    ],
)
async def test_what_is_listened_to_is_controlled(
    wire: Wire, tmp_path: Path, orders: tuple[ListeningOrder, ...], text: str
) -> None:
    assert (await ordered(wire, tmp_path, *orders))[-1] == Listened(text=text, refused=False)


@pytest.mark.parametrize("order", [ListeningOrder.PAUSE, ListeningOrder.RESUME, ListeningOrder.STOP])
async def test_nothing_is_there_to_control_without_a_listening(wire: Wire, order: ListeningOrder) -> None:
    async with wire() as wired:
        assert (await controlled(wired.pipeline.audio_out.music, order)).refused


async def test_the_hold_music_is_the_one_read_otherwise_without_a_listening(wire: Wire) -> None:
    async with wire(hold_music={"adapter": "file", "file": {"path": "hold.wav"}}) as wired:
        music = wired.pipeline.audio_out.music
        _ = await controlled(music, ListeningOrder.IN_ORDER)
        assert music.background.defaults[HOLD_MUSIC].reading == Reading(mode=Mode.IN_ORDER, repeat=True)


async def test_there_is_nothing_to_read_otherwise_without_any_music(wire: Wire) -> None:
    async with wire() as wired:
        assert (await controlled(wired.pipeline.audio_out.music, ListeningOrder.SHUFFLE)).refused


async def test_the_desk_says_to_wait_until_the_music_is_there() -> None:
    desk = ListeningDesk()
    assert (await desk.listen(asked()), await desk.control(ListeningOrder.STOP)) == (NOTHING_STARTED, NOTHING_STARTED)


async def test_the_desk_hands_what_is_asked_to_the_music(wire: Wire, tmp_path: Path) -> None:
    desk = ListeningDesk()
    async with wire(listening=library(tmp_path, "jazz")) as wired:
        desk.music = wired.pipeline.audio_out.music
        assert [(await desk.listen(asked())).refused, (await desk.control(ListeningOrder.STOP)).refused] == [
            False,
            False,
        ]
