from aican_encoder_onnx.domain.routes import closest, sentences, spans

ROUTES = [["stop", "halt"], [], ["yes"]]


def test_the_sentences_of_the_routes_follow_one_another() -> None:
    assert sentences(ROUTES) == ["stop", "halt", "yes"]


def test_each_route_spans_its_own_sentences() -> None:
    assert spans(ROUTES) == ((0, 2), (2, 2), (2, 3))


def test_each_route_is_as_close_as_its_closest_sentence() -> None:
    assert closest([0.2, 0.6, 0.4], ((0, 2), (2, 3))) == [0.6, 0.4]


def test_a_route_without_a_sentence_is_the_farthest() -> None:
    assert closest([0.2], ((0, 1), (1, 1))) == [0.2, -1.0]


def test_a_similarity_rounded_below_the_farthest_is_the_farthest() -> None:
    assert closest([-1.0000001], ((0, 1),)) == [-1.0]
