# ADR-009 — Smart Turn ends a sentence before the silence

**Date**: 2026-11-11, amended 2026-12-20
**Status**: accepted; amended on 2026-12-20: the features come from `transformers`, the domain asks the judge itself, a turn judged unfinished waits for `unfinished_silence`, and the settings sit in `[end_of_turn.smart_turn]`

## Context

A sentence ends after 0.8 s of silence. That silence is added to every turn before transcription can start, and a short pause mid-sentence while running still cuts a sentence in two (#4). Measured at home on 2026-11-10, a turn takes about 4 s from the end of a sentence to the first word heard, 0.8 s of which is this silence.

[Smart Turn v3.2](https://github.com/pipecat-ai/smart-turn), from the Pipecat project, is a model trained to tell from the audio, intonation included, whether a speaker has finished. It is small (8.7 MB for the CPU build), BSD 2-clause for code and weights, and runs on ONNX Runtime, already installed with faster-whisper. Its authors pair it with a voice activity detector such as Silero: after a short silence, they run it on the whole turn, up to its last 8 seconds, and run it again if speech resumes. They announce 10 to 65 ms per decision on a CPU and 96 % correct decisions in French for v3.0.

## Decision

- After a short pause, the ears ask Smart Turn whether the turn is finished, and end the sentence at once when it says so; the silence and the longest utterance still end it otherwise. A turn Smart Turn judged unfinished is kept open past the silence, up to `unfinished_silence`, so that a pause to think does not end it; new words bring back the usual silence. The rules are tested in `tests/features/hearing/abilities/listen/domain/test_heard.py` and `tests/features/hearing/domain/test_utterance.py`, and the short pause, `turn_threshold` and `unfinished_silence` are settings of `[end_of_turn.smart_turn]`, chosen with `adapter = "smart_turn"` of `[end_of_turn]`.
- The rule stays in the pure hearing domain: the domain says when a check is due, asks the judge the ability hands it through its `Turn` port, and closes the sentence on the answer.
- The model file is downloaded from Hugging Face at a pinned revision and cached like the Whisper models. Its input features come from `transformers`' `WhisperFeatureExtractor`, which Smart Turn's reference code uses, after the same zero-padding at the start and normalisation, so that Smart Turn does not depend on the speech recognizer.
- Smart Turn is chosen in the settings rather than imposed, so that it can be tried and compared on a real run.
- Each decision and each inference is logged, as [Diagnose](../diagnose.md) lists.

## Consequences

- A sentence can end before the silence would have ended it, and a pause mid-sentence no longer ends it unless Smart Turn judges the turn finished.
- Closing a sentence after a short pause broke the guarantee that an interruption is never dismissed as too short, which relied on a rule between the settings of the silence and of barge-in. Closing a sentence now forgets its voice in the barge-in window, so an interruption only counts the sentence in progress, and that rule between the settings is gone.
- The model runs in the listening loop, as Silero does: incoming audio waits during each decision, then is processed; nothing is lost. The log's stall lines and decision durations show what it costs.
- A wrong "finished" cuts a sentence that the next one completes, and Claude receives it in two parts. The threshold and the short pause are settings, to adjust from the logged probabilities.
- The 96 % were measured on French spoken calmly; nothing is known yet for speech while running.
- The first start with Smart Turn needs network access to Hugging Face.

## Alternatives considered

- **A shorter silence alone**: saves the same time, but cuts every pause mid-sentence, the opposite of what #4 asks.
- **Pipecat's `LocalSmartTurnAnalyzerV3`**: Pipecat brings its own pipeline, transport and process model; only the model is needed, as already decided for Silero.
- **faster-whisper's feature extractor**, the first choice: on the test recording it matched the reference `transformers` features to 3·10⁻⁶, but it tied Smart Turn to Whisper, so that replacing the speech recognizer would have broken the end of turn.
- **The GPU build of the model**: 32 MB and fp32; the CPU build already answers in tens of milliseconds, and the GPU is busy with Whisper and Voxtral.
