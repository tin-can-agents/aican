# ADR-034 — The bridge drops its own sentences heard back in the transcripts

**Date**: 2026-11-29
**Status**: proposed; amended on 2026-12-06 (#322): the filter is a text stage before the agent, in one shape with the hallucination filter, run on what the transcription reports rather than inside it; amended on 2026-12-06 (#327): the filter is an adapter in a package of its own

## Context

#35 asks that speaking through the phone's speaker no longer loops. In the trial of 2026-11-29, the phone on its speaker at full volume, the bridge received its own sentences as the speaker's words, distorted or cut: « que l'essai est un sens le milieu. » for « Pour que l'essai ait un sens, le micro… », « J'ai reçu les mots de moi. », « Encore l'écho. Remettons... », and three sentences of a reply in one message. Each one cut the reply in progress, reached Claude and brought an answer, which came back in turn.

The standard answer is acoustic echo cancellation on the audio, with the signal played as its reference ([ADR-027](ADR-027-every-brick-of-the-voice-chain-is-swappable-behind-a-port.md)), which the player already hands to its `Reference` port ([ADR-030](ADR-030-the-transport-pulls-what-it-sends-from-one-player.md)). Over a mobile network the echo comes back after a round trip whose delay varies, and nothing yet measures whether WebRTC's audio processing module or speexdsp can follow it. Meanwhile, the bridge knows the text of every sentence it plays and when it begins to play.

## Decision

- **A first step filters the transcripts.** After speech recognition, the bridge compares each transcript with the sentences it began to play shortly before, and drops a match, which turn taking receives as noise: it treats it as it treats a cough, and nothing reaches Claude.
- **The text filters are stages before the agent, of one shape.** A stage is the `TextStage` protocol of the understanding feature's domain, the feature that stands for the stages before the agent: it takes the words and gives the words, changed or not, to the next stage, a reply that answers without the agent, or nothing when it drops them. `through` runs the stages in order and stops at the first reply or at the first drop. Words and nothing are a plain `str` and `None`, and the reply is a type parameter, so a stage of any feature honours the protocol without importing another feature. The chain is static, in the composition root, with a stable order: the hallucination filter of the language pack, then this filter of the bridge's own words, then the stages that answer. The transcription only recognises and reports the words; the composition root runs the chain on them and tells turn taking a drop as noise. What each stage filters stays configurable, in the language packs and the settings. The acknowledgement and the stop run beside the agent, not in line, and stay outside this shape.
- **Turn taking tells each sentence with the moment it begins to play**, as a `Spoken` command. The conversation's shell hands it to a `SaidAloud` port, and does the same for the clips it plays itself.
- **The filter is a port**, `EchoFilter` of its contract package `aican-echo-filter`: it is told each sentence said and says whether words heard are an echo, both handed to it in lower case and without punctuation, as the bridge normalises words. `aican-echo-filter-none` lets everything through.
- **The rule is pure**, in the package of the filter, `aican-echo-filter-rapidfuzz`, and its values are settings.
- **The likeness is a protocol of that package**, `Likeness`, with [RapidFuzz](https://github.com/rapidfuzz/RapidFuzz) as its adapter, for its normalised Indel similarity over a whole text and over its best stretch.
- **The audio step is another port, not this one.** Echo cancellation takes the microphone's frames and the reference frames, timed, before voice detection, and gives cleaned frames; this filter takes a transcript and the sentences said, after recognition, and gives a verdict. One port for both would have no input or output in common, so each step keeps its own: the text stage reads it as `OwnWords`, in `transcribe/domain`; echo cancellation will be a port of the `listen` ability, fed by `Reference`. Both may run together, the filter catching what the cancellation lets through.
- **The settings follow the settings by port**: `[echo_filter]` names the adapter, or `none` to let every transcript through, and holds the rule's values, which speak of the need, not of the tool; the bridge hands them to the adapter, and a change to the section builds a new filter.

## Consequences

- Speaking through the speaker no longer loops through Claude: the echo is neither forwarded nor acknowledged.
- The echo still cuts the reply. Voice detection hears it before it is transcribed, so the reply stops, then resumes its sentence from the start once the echo is dropped, and the resumed sentence may come back again: the speaker can hear the same start several times. Only a step before voice detection, echo cancellation on the audio, removes that.
- With headphones, nothing comes back, and the filter only costs a risk: words of the speaker's that repeat a sentence the bridge just said, such as reading a sentence back, are dropped. The log line tells it, and `none` turns the filter off.
- The window counts from the start of a sentence, so the echo of a long sentence that ends late may come back after the window and pass.
- Only one example of the trial has its sentence known; the others are matched against sentences rebuilt from them, so the threshold rests on few measures. The traces of a next trial without headphones calibrate it.
- RapidFuzz adds one compiled package, without dependencies.
- A new text stage before the agent is one implementation of the protocol and one place in the chain: neither the transcription nor turn taking changes, as long as its reply is one turn taking already knows.
- A stage that changes the words changes what every later stage, the router and Claude receive; the filters only let them through or drop them.

## Alternatives considered

- **Echo cancellation on the audio first**, with WebRTC's audio processing module or speexdsp: the standard, and the only one that keeps the voice from cutting the reply, but its behaviour over a mobile round trip is unmeasured; it remains the next step of #35.
- **One port for both steps**: their inputs, outputs and places in the pipeline differ, so the port would have to accept either audio or text and answer either frames or a verdict.
- **`difflib` from the standard library**: no new dependency, but no best-stretch comparison, and its ratio is not an edit distance; matching a cut echo would mean writing the alignment by hand.
- **Exact comparison after normalisation**: none of the distorted echoes of the trial would match.
- **Ignoring any voice while the bridge speaks**: it would remove interruptions, which the speaker needs.
- **The filters inside the transcription**, as first built: each new step changed `Transcription` and its report, and the direct orders, which read the same words, kept a shape of their own.
- **A list of stages read from the settings**: set aside in #242 (question 7), since the order of the stages is stable and only their data changes.
- **The outcome of a stage as types of a shared module**: features never import each other, and the shared kernel holds only the lifecycle and settings events; a plain `str`, `None` and a type parameter for the reply need no shared type.
- **A window counted from the end of each sentence**: more exact, but the end is known only once its whole voice has arrived, while the echo of its start is already being transcribed.
