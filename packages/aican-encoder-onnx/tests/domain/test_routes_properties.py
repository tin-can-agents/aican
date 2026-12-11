from aican_encoder_onnx.domain.routes import closest, sentences, spans
from hypothesis import given
from hypothesis import strategies as st

routes = st.lists(st.lists(st.text()))


@given(routes)
def test_the_spans_give_each_route_its_sentences_back(examples: list[list[str]]) -> None:
    every = sentences(examples)
    assert [every[start:end] for start, end in spans(examples)] == examples


@given(routes, st.floats(min_value=-1.0, max_value=1.0))
def test_a_route_is_never_closer_than_its_sentences(examples: list[list[str]], similarity: float) -> None:
    scores = closest([similarity] * len(sentences(examples)), spans(examples))
    assert scores == [similarity if route else -1.0 for route in examples]
