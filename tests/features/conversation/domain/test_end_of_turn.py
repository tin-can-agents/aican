import pytest

from aican.features.conversation.domain.end_of_turn import (
    Combination,
    EndOfTurn,
    EndRule,
    is_complete,
    silence_before_the_end,
)

SETTLE = 1.25
WHOLE = "Where are we?"
CUT_SHORT = "I was wondering"


def rule(silence: float, *, over: float | None = None, whole: bool = False) -> EndRule:
    return EndRule(silence=silence, turn_probability=over, complete_text=whole)


def silence(combine: Combination, *rules: EndRule, text: str = WHOLE, probability: float | None = 0.5) -> float:
    return silence_before_the_end(EndOfTurn(rules=rules, combine=combine, settle=SETTLE), text, probability)


@pytest.mark.parametrize("combine", Combination)
def test_without_rules_the_settle_decides(combine: Combination) -> None:
    assert silence(combine) == SETTLE


@pytest.mark.parametrize("combine", Combination)
def test_a_lone_rule_that_holds_decides(combine: Combination) -> None:
    assert silence(combine, rule(2.0)) == 2.0


@pytest.mark.parametrize("combine", Combination)
def test_a_lone_rule_that_does_not_hold_leaves_the_settle(combine: Combination) -> None:
    assert silence(combine, rule(2.0, whole=True), text=CUT_SHORT) == SETTLE


def test_the_first_rule_wins_even_over_a_shorter_one() -> None:
    assert silence(Combination.FIRST_WINS, rule(2.0), rule(0.5)) == 2.0


def test_rules_that_all_agree_wait_for_the_longest_of_their_silences() -> None:
    assert silence(Combination.ALL_AGREE, rule(0.5), rule(2.0), rule(1.0)) == 2.0


def test_a_probability_at_the_threshold_is_not_over_it() -> None:
    assert silence(Combination.FIRST_WINS, rule(2.0, over=0.5)) == SETTLE


def test_a_probability_over_the_threshold_is_enough() -> None:
    assert silence(Combination.FIRST_WINS, rule(2.0, over=0.25)) == 2.0


def test_a_sentence_no_detector_judged_is_never_over_a_threshold() -> None:
    assert silence(Combination.FIRST_WINS, rule(2.0, over=0.0), probability=None) == SETTLE


def test_a_confident_judgement_does_not_make_up_for_a_text_cut_short() -> None:
    assert silence(Combination.FIRST_WINS, rule(2.0, over=0.25, whole=True), text=CUT_SHORT) == SETTLE


@pytest.mark.parametrize("text", ["Done.", "Done!", "Done?", "تم؟", "हो गया।"])
def test_a_text_that_ends_by_a_mark_of_the_end_is_complete(text: str) -> None:
    assert is_complete(text)


@pytest.mark.parametrize("ending", [" ", "\n", "\t", "\r", '"', "'", " »", "”", ")", "]"])
def test_what_closes_a_quotation_after_the_end_is_not_read(ending: str) -> None:
    assert is_complete(f"Done.{ending}")


@pytest.mark.parametrize("text", ["", "So", "So,", "So:", "So...", "So..", "So…", "So… »"])
def test_a_text_without_an_end_or_that_trails_off_is_not_complete(text: str) -> None:
    assert not is_complete(text)
