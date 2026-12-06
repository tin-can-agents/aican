from dataclasses import dataclass, field

from aican.features.understanding.domain.text_stages import TextStage, through


@dataclass(frozen=True, slots=True)
class Reply:
    words: str


@dataclass(frozen=True, slots=True)
class Dropping:
    dropped: str

    def __call__(self, words: str, /) -> str | None:
        return None if words == self.dropped else words


@dataclass(frozen=True, slots=True)
class Lowering:
    def __call__(self, words: str, /) -> str:
        return words.lower()


@dataclass(frozen=True, slots=True)
class Replying:
    asked: str

    def __call__(self, words: str, /) -> str | Reply:
        return Reply(words) if words == self.asked else words


@dataclass(slots=True)
class Witness:
    seen: list[str] = field(default_factory=list[str])

    def __call__(self, words: str, /) -> str:
        self.seen.append(words)
        return words


def chain(*stages: TextStage[Reply]) -> tuple[TextStage[Reply], ...]:
    return stages


def test_words_pass_an_empty_chain_unchanged() -> None:
    assert through(chain(), "Pause VLC") == "Pause VLC"


def test_words_pass_every_stage_that_lets_them_through() -> None:
    assert through(chain(Dropping("Thank you."), Replying("pause")), "What time is it?") == "What time is it?"


def test_each_stage_gets_the_words_the_stage_before_gave() -> None:
    assert through(chain(Lowering(), Replying("pause")), "Pause") == Reply("pause")


def test_a_stage_that_drops_the_words_gives_nothing() -> None:
    assert through(chain(Dropping("Thank you."), Replying("Thank you.")), "Thank you.") is None


def test_a_stage_that_replies_gives_its_reply() -> None:
    assert through(chain(Replying("Pause"), Dropping("Pause")), "Pause") == Reply("Pause")


def test_no_stage_runs_after_the_words_are_dropped() -> None:
    witness = Witness()
    _ = through(chain(Dropping("Thank you."), witness), "Thank you.")
    assert witness.seen == []


def test_no_stage_runs_after_a_reply() -> None:
    witness = Witness()
    _ = through(chain(Replying("Pause"), witness), "Pause")
    assert witness.seen == []
