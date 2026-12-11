import json
from datetime import UTC, datetime

from hypothesis import given
from hypothesis import strategies as st

from aican.features.history.abilities.keep_history.domain.message import AT, DIRECTORY, Message, line_of, oldest_kept

texts = st.text(max_size=20)
params = st.dictionaries(texts.filter(lambda key: key != "_meta"), texts | st.integers() | st.lists(texts), max_size=4)
moments = st.datetimes(min_value=datetime(2000, 1, 1, tzinfo=UTC).replace(tzinfo=None), timezones=st.just(UTC))


@given(params, moments)
def test_a_message_takes_one_line(given_params: dict[str, object], at: datetime) -> None:
    assert "\n" not in line_of(Message(conversation="c", directory="/work", at=at, params=given_params))


@given(params, moments)
def test_a_line_gives_back_what_the_agent_told(given_params: dict[str, object], at: datetime) -> None:
    line = line_of(Message(conversation="c", directory="/work", at=at, params=given_params))
    assert json.loads(line)["params"] == {**given_params, "_meta": {AT: at.isoformat(), DIRECTORY: "/work"}}


@given(st.text(st.characters(categories=["Cs"]), min_size=1))
def test_a_text_that_is_not_unicode_can_still_be_written(broken: str) -> None:
    line = line_of(
        Message(conversation="c", directory="/work", at=datetime(2026, 12, 11, tzinfo=UTC), params={"text": broken})
    )
    assert line.encode().decode() == line


@given(moments, st.integers(min_value=1, max_value=100))
def test_a_message_of_now_is_never_old(now: datetime, days: int) -> None:
    assert oldest_kept(now, days) < now
