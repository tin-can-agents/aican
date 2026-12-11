from hypothesis import given
from hypothesis import strategies as st

from aican.features.control.abilities.take_orders.domain.orders import (
    LONGEST_SENTENCE,
    Notification,
    Terms,
    notification_of,
)

KINDS = st.dictionaries(
    st.text(min_size=1, max_size=8),
    st.builds(
        Terms,
        expires_after=st.floats(min_value=0.1, max_value=3600.0),
        uninterruptible_for=st.floats(min_value=0.0, max_value=10.0),
    ),
    max_size=4,
)


def outcome_of(sentence: str, kind: str, terms: dict[str, Terms]) -> Notification | None:
    made = notification_of(sentence, kind, terms)
    return made if isinstance(made, Notification) else None


@given(st.text(), st.text(max_size=8), KINDS)
def test_a_notification_is_only_ever_of_a_known_kind_on_its_terms(
    sentence: str, kind: str, terms: dict[str, Terms]
) -> None:
    made = outcome_of(sentence, kind, terms)
    assert made is None or (made.kind in terms and made.terms == terms[made.kind])


@given(st.text(), st.text(max_size=8), KINDS)
def test_a_notification_says_something_never_longer_than_the_longest(
    sentence: str, kind: str, terms: dict[str, Terms]
) -> None:
    made = outcome_of(sentence, kind, terms)
    assert made is None or 0 < len(made.sentence) <= LONGEST_SENTENCE


@given(st.text(), st.text(max_size=8), KINDS)
def test_a_notification_holds_no_line_break(sentence: str, kind: str, terms: dict[str, Terms]) -> None:
    made = outcome_of(sentence, kind, terms)
    assert made is None or "\n" not in made.sentence
