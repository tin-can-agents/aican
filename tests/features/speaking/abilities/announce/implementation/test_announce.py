from dataclasses import dataclass, field

import pytest

from aican.features.speaking.abilities.announce.domain import ports
from aican.features.speaking.abilities.announce.domain.confirmations import Confirmation, Confirmations
from aican.features.speaking.abilities.announce.domain.wording import Wording
from aican.features.speaking.abilities.announce.implementation.announce import Announcements, Spoken

SOUND = b"\x01\x00" * 480
WORDING = Wording(
    none_at_work="None at work.",
    at_work=("Two at work.",),
    many_at_work="Silent many at work.",
    voice_lost="The voice is lost.",
    voice_starting="The voice is starting.",
    voice_failed="The voice could not start.",
    transport_changed="Connection switched.",
    transport_failed="Silent switch failed.",
    agent_failed="The agent could not start.",
    confirmations=Confirmations(
        general="Done.",
        by_order={
            "HassMediaPause": Confirmation(sentence="Paused.", on_channel={"programs": "Music paused."}, at_limit=None),
            "speak_louder": Confirmation(sentence="Louder.", on_channel={}, at_limit="At the loudest."),
        },
    ),
)


@dataclass(slots=True)
class Cache:
    pruned: list[str]
    name: str

    async def __call__(self, sentence: str, /) -> bytes | None:
        return None if sentence.startswith("Silent") else SOUND

    async def stored(self, sentence: str, /) -> bytes | None:
        return SOUND if sentence.endswith("starting.") else None

    async def prune(self) -> None:
        self.pruned.append(self.name)


@dataclass(slots=True)
class Voice:
    fingerprint: str = "first"
    pruned: list[str] = field(default_factory=list)

    def cache(self, name: str, /) -> Cache:
        return Cache(self.pruned, name)


async def recorded() -> Spoken:
    announcements = Announcements(wording=WORDING)
    voice: ports.Voice = Voice()
    await announcements.prepare(voice, live="first")
    return announcements.spoken_in("first")


def unrecorded() -> Spoken:
    return Announcements(wording=WORDING).spoken_in("first")


def test_no_warning_that_the_voice_is_lost_is_ready_before_it_is_recorded() -> None:
    assert unrecorded().voice_lost() is None


@pytest.mark.anyio
async def test_a_recorded_warning_that_the_voice_is_lost_gives_its_sentence_and_voice() -> None:
    assert (await recorded()).voice_lost() == ("The voice is lost.", SOUND)


def test_no_notice_that_the_voice_is_starting_is_ready_before_it_is_recorded() -> None:
    assert unrecorded().voice_starting() is None


@pytest.mark.anyio
async def test_a_recorded_notice_that_the_voice_is_starting_gives_its_sentence_and_voice() -> None:
    assert (await recorded()).voice_starting() == ("The voice is starting.", SOUND)


def test_no_notice_that_the_voice_could_not_start_is_ready_before_it_is_recorded() -> None:
    assert unrecorded().voice_failed() is None


@pytest.mark.anyio
async def test_a_recorded_notice_that_the_voice_could_not_start_gives_its_sentence_and_voice() -> None:
    assert (await recorded()).voice_failed() == ("The voice could not start.", SOUND)


def test_no_notice_that_the_transport_changed_is_ready_before_it_is_recorded() -> None:
    assert unrecorded().transport_changed() is None


@pytest.mark.anyio
async def test_a_recorded_notice_that_the_transport_changed_gives_its_sentence_and_voice() -> None:
    assert (await recorded()).transport_changed() == ("Connection switched.", SOUND)


@pytest.mark.anyio
async def test_a_notice_that_the_switch_of_the_transport_failed_without_voice_is_not_ready() -> None:
    assert (await recorded()).transport_failed() is None


def test_no_confirmation_of_an_order_is_ready_before_it_is_recorded() -> None:
    assert unrecorded().order_done("HassMediaPause", "programs", at_limit=False) is None


@pytest.mark.anyio
async def test_a_recorded_confirmation_says_what_the_order_did() -> None:
    assert (await recorded()).order_done("HassMediaPause", "programs", at_limit=False) == ("Music paused.", SOUND)


@pytest.mark.anyio
async def test_a_recorded_confirmation_of_an_order_of_no_known_type_is_the_general_one() -> None:
    assert (await recorded()).order_done(None, None, at_limit=False) == ("Done.", SOUND)


@pytest.mark.anyio
async def test_a_recorded_confirmation_of_an_order_that_met_its_bound_says_so() -> None:
    assert (await recorded()).order_done("speak_louder", "voice", at_limit=True) == ("At the loudest.", SOUND)


def test_no_announcement_is_ready_before_it_is_recorded() -> None:
    assert unrecorded()(2) is None


@pytest.mark.anyio
async def test_a_recorded_announcement_gives_its_sentence_and_voice() -> None:
    assert (await recorded())(2) == ("Two at work.", SOUND)


@pytest.mark.anyio
async def test_a_single_agent_at_work_has_no_announcement() -> None:
    assert (await recorded())(1) is None


@pytest.mark.anyio
async def test_an_announcement_without_voice_is_not_played() -> None:
    assert (await recorded())(3) is None


@pytest.mark.anyio
async def test_the_number_of_announcements_ready_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("INFO")
    _ = await recorded()
    assert "12 announcements ready" in caplog.text


@pytest.mark.anyio
async def test_before_the_voice_is_ready_the_announcements_kept_from_before_are_said() -> None:
    announcements = Announcements(wording=WORDING)
    await announcements.recall(Voice())
    spoken = announcements.spoken_in("first")
    assert (spoken.voice_starting(), spoken.voice_lost()) == (("The voice is starting.", SOUND), None)


@pytest.mark.anyio
async def test_the_clips_of_the_live_voice_are_kept_while_another_is_voiced() -> None:
    announcements = Announcements(wording=WORDING)
    await announcements.prepare(Voice("first"), live="first")
    await announcements.prepare(Voice("second"), live="first")
    await announcements.prepare(Voice("third"), live="first")
    assert sorted(announcements.voices) == ["first", "third"]


@pytest.mark.anyio
async def test_the_announcements_voiced_prune_their_cache() -> None:
    voice = Voice()
    await Announcements(wording=WORDING).prepare(voice, live="first")
    assert voice.pruned == ["announcements"]


def test_no_notice_that_the_agent_could_not_start_is_ready_before_it_is_recorded() -> None:
    assert unrecorded().agent_failed() is None


@pytest.mark.anyio
async def test_a_recorded_notice_that_the_agent_could_not_start_gives_its_sentence_and_voice() -> None:
    assert (await recorded()).agent_failed() == ("The agent could not start.", SOUND)
