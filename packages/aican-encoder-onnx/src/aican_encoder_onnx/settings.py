from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field


class OnnxSettings(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", frozen=True, strict=True)
    model: str = Field(
        default="Qdrant/paraphrase-multilingual-MiniLM-L12-v2-onnx-Q",
        description="The Hugging Face repository of the encoder.",
    )
    file: str = Field(default="model_optimized.onnx", description="The ONNX model in that repository.")
    tokenizer: str = Field(default="tokenizer.json", description="The tokenizer in that repository.")
    revision: str = Field(
        default="faf4aa4225822f3bc6376869cb1164e8e3feedd0",
        description=(
            "The commit, branch or tag of the repository to download. Another encoder changes the cosine "
            "similarities, so the thresholds may need calibrating again."
        ),
    )
