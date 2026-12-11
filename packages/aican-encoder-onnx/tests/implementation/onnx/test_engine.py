from collections.abc import Sequence

import numpy as np
from aican_encoder_onnx.implementation.onnx.engine import Vectors, router

AXES = {"stop": (1.0, 0.0), "yes": (0.0, 1.0), "meh": (0.6, 0.8)}


def along_axes(texts: Sequence[str]) -> Vectors:
    return np.array([AXES[text] for text in texts], dtype=np.float32)


def test_each_route_scores_its_closest_example() -> None:
    assert router(along_axes, [["stop", "meh"], ["yes"]])("meh") == [1.0, 0.800000011920929]


def test_a_route_scores_by_cosine_similarity() -> None:
    assert router(along_axes, [["stop"], ["yes"]])("stop") == [1.0, 0.0]
