from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from aican_kernel.adapter import Schema

DEFAULT_ADAPTER: Final = "rapidfuzz"
WINDOW: Final = "window"
FEWEST_WORDS: Final = "fewest_words"
LIKENESS: Final = "likeness"
HANDED: Final = frozenset({WINDOW, FEWEST_WORDS, LIKENESS})

SCHEMA: Final[Schema] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "title": "echo_filter",
    "description": (
        "What recognises the bridge's own sentences heard back by the speaker's microphone. The keys below are "
        "shared by every adapter; the settings of one adapter live in the table named after it."
    ),
    "type": "object",
    "properties": {
        "adapter": {
            "type": "string",
            "minLength": 1,
            "default": DEFAULT_ADAPTER,
            "description": (
                "Name of the echo filter adapter, as its package registers it in the entry point group "
                "aican.echo_filters: `rapidfuzz`, which compares each transcript with what the bridge said, or "
                "`none`, which lets every transcript through, as with headphones. Changing it, or any key of the "
                "section, rebuilds the filter, which knows none of the sentences said before."
            ),
        },
        WINDOW: {
            "type": "number",
            "exclusiveMinimum": 0,
            "default": 20.0,
            "description": (
                "How long after a sentence begins to play its words may come back, in seconds: the length of "
                "the sentence, the silence that ends an utterance and the transcription."
            ),
        },
        FEWEST_WORDS: {
            "type": "integer",
            "exclusiveMinimum": 0,
            "default": 4,
            "description": (
                "The fewest words compared as a fragment of what was said; fewer are an echo only when they "
                "match one whole sentence."
            ),
        },
        LIKENESS: {
            "type": "number",
            "exclusiveMinimum": 0,
            "maximum": 1,
            "default": 0.75,
            "description": (
                "How alike, above 0 and at most 1, a transcript must be with what was said to be dropped. The "
                "one known echo of the trial of #35 scores 0.82; the speaker's own sentences tried in the "
                "tests score 0.68 and below."
            ),
        },
    },
    "additionalProperties": {
        "type": "object",
        "description": "The settings of one adapter, named after it, which only that adapter reads.",
    },
}
