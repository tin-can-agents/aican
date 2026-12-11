from aican_telemetry_sink.reports import FinishedTurn, Forwarded, Understood
from aican_telemetry_sink_opentelemetry.domain.attributes import forwarded_attributes, turn_attributes
from hypothesis import given
from hypothesis import strategies as st

TURNS = st.builds(
    FinishedTurn,
    start=st.floats(),
    end=st.floats(),
    steps=st.tuples(),
    interrupted=st.booleans(),
    response=st.none() | st.floats(),
)
FORWARDED = st.builds(
    Forwarded,
    text=st.text(),
    interrupted=st.booleans(),
    understood=st.builds(
        Understood,
        route=st.none() | st.text(),
        ranking=st.lists(st.tuples(st.text(), st.floats(allow_nan=False))).map(tuple),
        fallback=st.none() | st.text(),
    ),
    voice_end=st.floats(),
    at=st.floats(),
)


@given(TURNS)
def test_a_turn_tells_a_response_only_when_it_has_one(turn: FinishedTurn) -> None:
    assert ("response.latency" in turn_attributes(turn)) == (turn.response is not None)


@given(FORWARDED)
def test_no_attribute_of_an_utterance_is_missing_its_value(report: Forwarded) -> None:
    assert None not in forwarded_attributes(report, 0).values()


@given(FORWARDED)
def test_the_ranking_keeps_every_route_with_its_score(report: Forwarded) -> None:
    assert forwarded_attributes(report, 0)["aican.route.ranking"] == tuple(
        {"route": name, "score": score} for name, score in report.understood.ranking
    )
