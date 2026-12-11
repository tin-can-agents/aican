from dataclasses import dataclass
from functools import partial
from typing import TYPE_CHECKING, Final, Protocol, override

import numpy as np
import numpy.typing as npt
import onnxruntime as ort
from aican_encoder.ports import Encoder
from huggingface_hub import hf_hub_download
from tokenizers import Tokenizer

from aican_encoder_onnx.domain.routes import closest, sentences, spans

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

    from aican_encoder_onnx.domain.routes import Span

LONGEST: Final = 128

type Vectors = npt.NDArray[np.float32]


class Session(Protocol):
    def run(
        self, output_names: None, input_feed: Mapping[str, npt.NDArray[np.int64]]
    ) -> Sequence[npt.NDArray[np.float32]]: ...


class Encoding(Protocol):
    @property
    def ids(self) -> list[int]: ...
    @property
    def attention_mask(self) -> list[int]: ...


class Tokenizing(Protocol):
    def encode_batch(self, texts: list[str], /) -> Sequence[Encoding]: ...
    def enable_truncation(self, max_length: int) -> None: ...
    def enable_padding(self) -> None: ...


class Download(Protocol):
    def __call__(self, repo_id: str, filename: str, /, *, revision: str) -> str: ...


class StartSession(Protocol):
    def __call__(self, path: str, /, *, sess_options: ort.SessionOptions, providers: list[str]) -> Session: ...


@dataclass(frozen=True, slots=True, kw_only=True)
class Runtime:
    hf_hub_download: Download
    session: StartSession
    tokenizer: Callable[[str], Tokenizing]


class Embed(Protocol):
    def __call__(self, texts: Sequence[str]) -> Vectors: ...


def _row_sums(matrix: Vectors) -> Vectors:
    return (matrix @ np.ones_like(matrix[:1]).T)[:, 0]


def _normalized(vectors: Vectors) -> Vectors:
    lengths = np.sqrt(_row_sums(vectors * vectors)).astype(np.float32)
    return (vectors / lengths[:, np.newaxis]).astype(np.float32)


@dataclass(frozen=True, slots=True)
class OnnxEncoder(Encoder):
    session: Session
    tokenizer: Tokenizing

    def __call__(self, texts: Sequence[str]) -> Vectors:
        encodings = self.tokenizer.encode_batch(list(texts))
        ids = np.array([encoding.ids for encoding in encodings], dtype=np.int64)
        mask = np.array([encoding.attention_mask for encoding in encodings], dtype=np.int64)
        feed = {"input_ids": ids, "attention_mask": mask, "token_type_ids": np.zeros_like(ids)}
        tokens = self.session.run(None, feed)[0]
        weights = mask.astype(np.float32)
        summed = (weights[:, np.newaxis, :] @ tokens)[:, 0, :]
        counts = np.maximum(_row_sums(weights), np.float32(1.0))
        return _normalized((summed / counts[:, np.newaxis]).astype(np.float32))

    @override
    def scorer(self, examples: Sequence[Sequence[str]], /) -> Router:
        return router(self, examples)


def loaded(runtime: Runtime, repository: str, file: str, tokenizer_file: str, revision: str) -> OnnxEncoder:
    options = ort.SessionOptions()
    options.inter_op_num_threads = 1
    options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    model = runtime.hf_hub_download(repository, file, revision=revision)
    tokenizer = runtime.tokenizer(runtime.hf_hub_download(repository, tokenizer_file, revision=revision))
    tokenizer.enable_truncation(max_length=LONGEST)
    tokenizer.enable_padding()
    return OnnxEncoder(
        session=runtime.session(model, sess_options=options, providers=["CPUExecutionProvider"]),
        tokenizer=tokenizer,
    )


@dataclass(frozen=True, slots=True)
class Router:
    embed: Embed
    examples: Vectors
    spans: tuple[Span, ...]

    def __call__(self, text: str) -> list[float]:
        similarities = np.ravel(self.examples @ self.embed([text]).T).astype(np.float32)
        return closest([float(similarity) for similarity in similarities], self.spans)


def router(embed: Embed, examples: Sequence[Sequence[str]]) -> Router:
    return Router(embed=embed, examples=embed(sentences(examples)), spans=spans(examples))


start: Final = partial(
    loaded,
    Runtime(hf_hub_download=hf_hub_download, session=ort.InferenceSession, tokenizer=Tokenizer.from_file),
)
