from dataclasses import dataclass

from aican.features.speaking.domain.text_stages import Passed, TextStage, Trimmed, through


@dataclass(frozen=True, slots=True)
class Cutting:
    opening: str

    def __call__(self, text: str, /) -> str | Trimmed:
        if text.startswith(self.opening):
            return Trimmed(kept=text.removeprefix(self.opening), removed=self.opening, reason="cut")
        return text


@dataclass(frozen=True, slots=True)
class Lowering:
    def __call__(self, text: str, /) -> str:
        return text.lower()


def chain(*stages: TextStage) -> tuple[TextStage, ...]:
    return stages


def test_a_text_passes_an_empty_chain_unchanged() -> None:
    assert through(chain(), "Here it is.") == Passed(text="Here it is.", trims=())


def test_a_stage_that_trims_gives_what_it_kept_to_the_next_stage() -> None:
    assert through(chain(Cutting("Right, "), Lowering()), "Right, Here it is.").text == "here it is."


def test_a_stage_may_change_a_text_without_a_trim() -> None:
    assert through(chain(Lowering()), "Here it is.") == Passed(text="here it is.", trims=())


def test_the_chain_keeps_each_trim_in_order() -> None:
    assert through(chain(Cutting("Right, "), Cutting("Well, ")), "Right, Well, Here.").trims == (
        Trimmed(kept="Well, Here.", removed="Right, ", reason="cut"),
        Trimmed(kept="Here.", removed="Well, ", reason="cut"),
    )


def test_a_trim_that_keeps_nothing_is_set_aside_and_the_text_stays() -> None:
    assert through(chain(Cutting("Right.")), "Right.") == Passed(text="Right.", trims=())


def test_a_trim_that_keeps_only_spaces_is_set_aside_too() -> None:
    assert through(chain(Cutting("Right.")), "Right.  ") == Passed(text="Right.  ", trims=())
