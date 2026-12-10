# ADR-034 — The text stages before the agent share one shape, and none of them filters the bridge's own words

**Date**: 2026-11-29
**Status**: proposed; amended on 2026-12-06 (#322): the filter is a text stage before the agent, in one shape with the hallucination filter, run on what the transcription reports rather than inside it; amended on 2026-12-06 (#327): the filter is an adapter in a package of its own; amended on 2026-12-10 (#293): the filter of the bridge's own words is removed, and the echo is handled on the sound only

## Context

#35 asks that speaking through the phone's speaker no longer loops. In the trial of 2026-11-29, the phone on its speaker at full volume, the bridge received its own sentences as the speaker's words, distorted or cut: « que l'essai est un sens le milieu. » for « Pour que l'essai ait un sens, le micro… », « J'ai reçu les mots de moi. », « Encore l'écho. Remettons... », and three sentences of a reply in one message. Each one cut the reply in progress, reached Claude and brought an answer, which came back in turn.

The standard answer is acoustic echo cancellation on the audio, with the signal played as its reference ([ADR-027](ADR-027-every-brick-of-the-voice-chain-is-swappable-behind-a-port.md)), which the player already hands to its `Reference` port ([ADR-030](ADR-030-the-transport-pulls-what-it-sends-from-one-player.md)). Over a mobile network the echo comes back after a round trip whose delay varies, and nothing then measured whether WebRTC's audio processing module or speexdsp could follow it. The bridge knew the text of every sentence it played and when it began to play, so a first step filtered the transcripts: for twenty seconds, a transcript that resembled, by RapidFuzz's likeness, a sentence the bridge had begun to play was dropped as noise.

That filter compared words, not sound, so it could not tell the bridge's voice heard back from the speaker repeating, confirming or giving the same order. In a voice trial, the speaker said « put the player on pause », transcribed right and with good confidence, a few seconds after the bridge had said the same sentence: the filter dropped it, and the order never reached the assistant nor the player (#293). Since then, the sound heard goes through WebRTC's echo canceller with what was played as its reference, and the delay of the echo is followed as it drifts. The maintainer decided on 2026-12-06 to switch the filter off, then to remove it: the echo is handled on the sound only.

## Decision

- **The text stages before the agent are of one shape.** A stage is the `TextStage` protocol of the understanding feature's domain, the feature that stands for the stages before the agent: it takes the words and gives the words, changed or not, to the next stage, a reply that answers without the agent, or nothing when it drops them. `through` runs the stages in order and stops at the first reply or at the first drop. Words and nothing are a plain `str` and `None`, and the reply is a type parameter, so a stage of any feature honours the protocol without importing another feature. The chain is static, in the composition root, with a stable order: the hallucination filter of the language pack, then the stages that answer. The transcription only recognises and reports the words; the composition root runs the chain on them and tells turn taking a drop as noise. What each stage filters stays configurable, in the language packs and the settings. The acknowledgement and the stop run beside the agent, not in line, and stay outside this shape.
- **No stage filters the bridge's own words.** No stage compares a transcript with what the bridge said: words of the speaker identical or close to a sentence the bridge has just said reach the assistant, or the tool they order, like any other. The echo is taken out of the sound, before voice detection, by the input processing.
- **Turn taking does not tell what the bridge says.** Nothing reads the text of the sentences played once they are voiced, so turn taking gives no command for each sentence that starts to play, and the conversation's shell hands the clips it plays itself to nothing but the speaker.

## Consequences

- An order or a sentence the speaker repeats after the bridge, such as reading a sentence back or confirming an order, is no longer dropped.
- Without headphones, whatever echo the cancellation lets through reaches the assistant as the speaker's words: the cancellation and the following of its delay are the only protection, and a session on a loudspeaker relies on them being set for its network.
- The echo filter's contract, its two adapters, its conformance suite, its settings and RapidFuzz leave the workspace.
- A new text stage before the agent is one implementation of the protocol and one place in the chain: neither the transcription nor turn taking changes, as long as its reply is one turn taking already knows.
- A stage that changes the words changes what every later stage, the router and Claude receive; the filters only let them through or drop them.

## Alternatives considered

- **Filtering the transcripts against the sentences the bridge said**, with RapidFuzz's normalised Indel similarity over a whole text and its best stretch: the first step taken here, and removed. It drops the speaker's own words whenever they repeat a sentence of the bridge, which no likeness threshold avoids, since the words are the same; only the sound tells the two apart.
- **That filter switched off by default**, kept as an adapter to turn on: a setting that loses orders when turned on, kept for a case the cancellation on the sound covers.
- **`difflib` from the standard library**, for the same filter: no best-stretch comparison, and its ratio is not an edit distance.
- **Exact comparison after normalisation**: none of the distorted echoes of the trial would match, and it would still drop the speaker's exact repetitions.
- **Ignoring any voice while the bridge speaks**: it would remove interruptions, which the speaker needs.
- **The filters inside the transcription**, as first built: each new step changed `Transcription` and its report, and the direct orders, which read the same words, kept a shape of their own.
- **A list of stages read from the settings**: set aside in #242 (question 7), since the order of the stages is stable and only their data changes.
- **The outcome of a stage as types of a shared module**: features never import each other, and the shared kernel holds only the lifecycle and settings events; a plain `str`, `None` and a type parameter for the reply need no shared type.
