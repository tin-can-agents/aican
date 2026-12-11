from array import array
from dataclasses import dataclass, field

from hypothesis import given
from hypothesis import strategies as st

from aican.features.speaking.abilities.mix.domain.channels import Kind, Pausing, Treatment, channels
from aican.features.speaking.abilities.mix.domain.ducking import DuckingRules
from aican.features.speaking.abilities.mix.domain.levels import FIXED
from aican.features.speaking.abilities.mix.domain.mixing import empty_mix
from aican.features.speaking.abilities.mix.domain.played import Played
from aican.features.speaking.abilities.mix.implementation.player import Player


def at_16_bits(summed: bytes, _size: int, /) -> bytes:
    return array("h", (max(-32768, min(32767, round(sample))) for sample in array("f", summed))).tobytes()


@dataclass(frozen=True, slots=True, kw_only=True)
class Play:
    kind: Kind
    pcm: bytes


@dataclass(frozen=True, slots=True, kw_only=True)
class Pull:
    size: int
    due: float


@dataclass(frozen=True, slots=True, kw_only=True)
class Hear:
    talking: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class Stop:
    kind: Kind


@dataclass(frozen=True, slots=True, kw_only=True)
class Sent:
    pcm: bytes
    at: float


@dataclass
class RecordedReference:
    played: list[Played] = field(default_factory=list[Played])

    def __call__(self, played: Played, /) -> None:
        self.played.append(played)


SOUND = st.lists(st.integers(min_value=-32768, max_value=32767), min_size=1, max_size=12).map(
    lambda values: array("h", values).tobytes()
)
TREATMENT = st.builds(Treatment, gain=st.floats(min_value=0.0, max_value=4.0), pausing=st.sampled_from(list(Pausing)))
TREATMENTS = st.fixed_dictionaries(dict.fromkeys(Kind, TREATMENT))
DUCKING = st.builds(
    DuckingRules,
    lowered=st.floats(min_value=0.0, max_value=0.99),
    drop=st.integers(min_value=1, max_value=8),
    fade=st.integers(min_value=1, max_value=8),
    quiet=st.integers(min_value=0, max_value=8),
    rise=st.integers(min_value=1, max_value=8),
)
ACTION = st.one_of(
    st.builds(Play, kind=st.sampled_from(list(Kind)), pcm=SOUND),
    st.builds(Pull, size=st.integers(min_value=1, max_value=6).map(lambda samples: samples * 2), due=st.floats(0, 1e6)),
    st.builds(Hear, talking=st.booleans()),
    st.builds(Stop, kind=st.sampled_from(list(Kind))),
)
TOOLS_PLAYING = st.builds(Play, kind=st.just(Kind.PROGRAMS), pcm=SOUND)


def _acted(player: Player, action: Play | Pull | Hear | Stop) -> list[Sent]:
    match action:
        case Play(kind=kind, pcm=pcm):
            player.play(kind, pcm)
        case Pull(size=size, due=due):
            return [Sent(pcm=player(size, due), at=due)]
        case Hear(talking=talking):
            player.hear(talking=talking)
        case Stop(kind=kind):
            player.stop(kind)
    return []


def sent_and_referenced(
    treatments: dict[Kind, Treatment], ducking: DuckingRules, actions: list[Play | Pull | Hear | Stop]
) -> tuple[list[Played], list[Played]]:
    reference = RecordedReference()
    player = Player(
        master=at_16_bits,
        clock=lambda: 0.0,
        reference=reference,
        mix=empty_mix(channels=channels(treatments), ducking=ducking, held=None),
    )
    sent = [each for action in actions for each in _acted(player, action)]
    return [Played(pcm=each.pcm, at=each.at) for each in sent if each.pcm], reference.played


@given(TREATMENTS, DUCKING, TOOLS_PLAYING, st.lists(ACTION, max_size=24))
def test_the_reference_is_exactly_what_the_transport_is_given_with_the_tools_playing(
    treatments: dict[Kind, Treatment], ducking: DuckingRules, tools: Play, actions: list[Play | Pull | Hear | Stop]
) -> None:
    sent, referenced = sent_and_referenced(treatments, ducking, [tools, *actions])
    assert referenced == sent


def test_the_tools_sound_reaches_the_reference_lowered_and_cut_as_it_is_sent() -> None:
    treatments = {kind: Treatment(gain=4.0, pausing=Pausing.PASSES, trim=FIXED) for kind in Kind}
    ducking = DuckingRules(lowered=0.5, drop=1, fade=1, quiet=0, rise=1)
    loud = array("h", (20000, 20000)).tobytes()
    actions: list[Play | Pull | Hear | Stop] = [
        Play(kind=Kind.PROGRAMS, pcm=loud),
        Play(kind=Kind.VOICE, pcm=loud),
        Hear(talking=True),
        Pull(size=4, due=3.5),
    ]
    sent, referenced = sent_and_referenced(treatments, ducking, actions)
    assert referenced == sent == [Played(pcm=array("h", (32767, 32767)).tobytes(), at=3.5)]
