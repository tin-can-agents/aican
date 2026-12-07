from aican_encoder_onnx.settings import OnnxSettings


def test_the_default_encoder_is_pinned_to_a_revision() -> None:
    settings = OnnxSettings()
    assert (settings.model, settings.file, settings.tokenizer, settings.revision) == (
        "Qdrant/paraphrase-multilingual-MiniLM-L12-v2-onnx-Q",
        "model_optimized.onnx",
        "tokenizer.json",
        "faf4aa4225822f3bc6376869cb1164e8e3feedd0",
    )


def test_another_encoder_is_named_in_the_table() -> None:
    settings = OnnxSettings.model_validate({"model": "example/encoder-onnx", "revision": "main"})
    assert (settings.model, settings.revision) == ("example/encoder-onnx", "main")
