import json

from aican_agent_output_socket.domain.requests import Loaded, loaded, refusal, request_of, unknown
from hypothesis import given
from hypothesis import strategies as st

values = st.recursive(
    st.none() | st.booleans() | st.integers() | st.text(),
    lambda inner: st.lists(inner, max_size=3) | st.dictionaries(st.text(), inner, max_size=3),
    max_leaves=10,
)
ids = st.text() | st.integers() | st.none()


@given(values)
def test_whatever_is_asked_gets_a_request_of_a_known_kind(message: object) -> None:
    assert type(request_of(message)).__name__ in {"Listed", "Loaded", "Refused", "Ignored"}


@given(ids)
def test_an_answer_carries_the_identifier_of_its_request(id_: str | int | None) -> None:
    assert json.loads(loaded(id_))["id"] == id_


@given(ids, st.text())
def test_a_refusal_carries_the_identifier_of_its_request(id_: str | int | None, conversation: str) -> None:
    assert json.loads(refusal(unknown(Loaded(id=id_, conversation=conversation))))["id"] == id_
