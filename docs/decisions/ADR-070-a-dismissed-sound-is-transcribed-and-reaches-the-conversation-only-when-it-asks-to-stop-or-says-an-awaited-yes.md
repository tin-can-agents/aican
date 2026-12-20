# ADR-070 — A dismissed sound is transcribed and reaches the conversation only when it asks to stop or says an awaited yes

**Date**: 2026-12-09, amended 2026-12-20
**Status**: accepted; amended on 2026-12-20: the words of a dismissed sound go through the text stages every transcript goes through, which no longer filter the bridge's own words

## Context

On the move on 2026-12-08, over 4G with Mumble, a single « stop » said to stop a background task was lost twice before a repeated « stop stop » got through (#426). Replayed offline through Silero and Whisper, the recorded takes show why:

- The loud part of a short « stop », its vowel, lasts about 0.12 s. Silero's score crosses its threshold about 0.1 s after the loudness began, when the vowel is already over. A frame counted as voice only when it was loud and scored as voice on the same frame, so the word kept from 0.02 to 0.18 s of voice depending on the frame size and on Silero's state, under the 0.2 s of `shortest_voice` the speaker had set, and under its default. One « stop » was dismissed with 0.16 s of voice; the other started no utterance at all and left no line in the log.
- Of the 32 sounds dismissed that day, Whisper heard two stops, a few short words such as « oui » or « ok », and mostly noise transcribed as « Merci. » or « Sous-titrage ST' 501 », or the bridge's own sentences coming back. Lowering `shortest_voice` far enough to keep every stop would send all of them to Claude.

The turn taking of [ADR-037](ADR-037-a-short-word-cuts-what-the-bridge-plays-unless-it-approves.md) already lets a short stop cut the voice once it is transcribed, and the stop route of [ADR-010](ADR-010-semantic-routing-chooses-the-acknowledgement-and-detects-a-stop.md) recognises it. The word was lost before either could act. The maintainer decided that a short stop must always get through, and that only stops are kept from what is dismissed.

On 2026-12-14, a short « oui » said to confirm the end of the session ([ADR-011](ADR-011-a-goodbye-ends-the-agents-session.md)) was dismissed the same way: the wait for the yes ran out and the session went on. While the bridge waits for that yes, a yes is the one answer the speaker is expected to give, and it is usually a single short word.

## Decision

- **A score credits the loud sound heard just before it.** A frame carries whether it is loud and whether Silero scores it as voice; a score credits the loud frames heard within `voice_activity.voice_lag` before it, so that the vowel of a short word counts as voice. The hearing domain does it on the frames it holds, without delaying anything it reports.
- **A loud sound without voice is dismissed too.** A loud sound that no score ever credits no longer goes unnoticed: it is held, without starting the voice, until a silence ends it, and then dismissed like a sound with too little voice. A dismissed sound carries its audio and the moment its loud part ended.
- **Each dismissed sound is transcribed, and is kept only when it asks to stop or says an awaited yes.** The transcription that follows the utterances also takes the dismissed sounds, in the order they were heard. The words go through the same text stages as any transcript, which drop the hallucinations. They are kept when the stop route takes them, and, only while turn taking waits for the speaker's yes to end the session, when they are a yes of the language pack's `yes` list; turn taking says after each step whether it waits for that yes, and the entry point keeps it beside the other flags of what is heard. A kept sound then reaches the conversation as an utterance does: its speech starts, if no voice had started it, ends, and its words are transcribed. Any other sound stays dismissed, as before: a sound that held some voice reaches the conversation as a dismissed sound, and a sound without voice reaches nothing.
- **The decision is pure.** What a dismissed sound becomes, from its voice and from why its words are kept, a stop, a yes or nothing, is a function of the transcription's domain; the shell transcribes, the entry point says why the words are kept and turns each outcome into the conversation's events.

## Consequences

- A short « stop » reaches turn taking, which cuts the voice while the bridge speaks and reaches Claude as a stop while it is silent, as for any other stop.
- A dismissed sound reaches the conversation later than before, by the time Whisper takes to transcribe it, a few hundred milliseconds on the GPU, and after any utterance still waiting to be transcribed.
- Whisper transcribes every dismissed sound: about thirty a day on 2026-12-08, more with a loud background, since a loud sound without voice may now last up to `voice_activity.longest`. The stop route's strict threshold keeps a noise transcribed as a word from becoming a stop.
- A short « oui » or « ok » still never reaches Claude. A short yes said while the bridge waits for one ends the session, and the log says why the sound was kept.
- Treating a loud sound without voice as a dismissed sound, so that it can be kept as a stop, was not asked by the maintainer: it came with this change, to keep the stop that started no utterance.

## Alternatives considered

- **Lowering `shortest_voice` alone**: a stop may keep only 0.02 s of voice, and every noise transcribed as « Merci. » would reach Claude.
- **Crediting the score alone, without transcribing what is dismissed**: a stop said quickly, or on a poor network, still falls under `shortest_voice`.
- **Transcribing what is dismissed alone, without crediting the score**: the stop that started no utterance would still be lost, unless every loud sound were transcribed, and the voice of short words would stay too short to interrupt.
- **Keeping every short word transcribed, « oui » and « ok » included**: set aside by the maintainer; only stops are kept, and a yes only while it is awaited.
- **Deciding the stop on the word « stop » alone**: the stop route recognises other ways of asking to stop, and refuses those that only quote the word.
