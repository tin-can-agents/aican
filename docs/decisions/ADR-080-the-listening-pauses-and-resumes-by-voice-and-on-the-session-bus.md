# ADR-080 — The listening pauses and resumes by voice and on the session bus

**Date**: 2026-12-11
**Status**: accepted

## Context

The bridge hands every sentence it hears to the assistant, which answers it aloud. Nothing let the speaker stop it for a while, to talk with someone nearby or to say a sentence meant for nobody (#314, split from #122). A stop cuts the voice and the work, but the next sentence reaches the assistant again.

The maintainer decided on #122 and #314, from 2026-11-30 to 2026-12-06: a fixed phrase pauses the listening and another resumes it, each confirmed by a sound of its own; while it is paused, no sentence reaches the assistant nor is acknowledged, the agents go on working, the replies wait for the resume, the hold music stops and the recording is suspended; the direct orders for what plays still work, an order not recognised is lost and a stop alone is ignored; the bridge's D-Bus interface pauses and resumes too. [ADR-067](ADR-067-every-sound-travels-on-a-channel-of-its-kind-with-its-priority-gain-and-behaviour-during-a-pause.md) then gave each channel of the mix its behaviour during such a pause, which nothing switched on yet; the maintainer set the defaults on 2026-12-09, the programs waiting among them, where #314 had their sound go on. The later decision holds.

## Decision

- **The pause is a state of turn taking**, asked by `PauseAsked` and ended by `ResumeAsked`; its rules are scenarios of `tests/features/conversation/domain/turn_taking.feature`. Turn taking asks the shell for `PauseListening` and `ResumeListening`, and the shell switches the mix, the recording and what is prepared of an acknowledgement in one place, `ListeningSwitch`.
- **The phrases are exact.** A transcript pauses or resumes only when the whole of it is one of the phrases of the language pack's `[listening]`, whatever its case, its punctuation and its apostrophe. They are looked for before the hallucinations, the orders and the meaning of the words.
- **While it is paused, only an order that names a tool or a channel is taken.** An order without a name, such as « pause », is lost as any sentence is: said to someone else, it is as likely as not to be no order. An order that fails is lost too, since it would otherwise reach the assistant, and one that runs is confirmed by nothing; the assistant is told of it with the speaker's next words, as of any ([ADR-054](ADR-054-the-bridge-runs-an-order-that-names-a-tool-from-its-accepted-sheet-recognised-with-hassil.md)).
- **What the bridge says waits in turn taking; what plays waits in the mix.** A reply, an announcement or a notification that comes during the pause is not voiced before the resume, and a notification does not expire meanwhile. What is already playing stops or goes on as its channel's `during_pause` says.
- **The sounds of the switch are two tones, on a channel of their own**, `SIGNAL`, at the voice's priority, which plays at once and passes a pause: a sound on the voice's channel would wait with it. They are computed, so there is no file to ship nor setting to choose.
- **Words said before the pause leave at once**, without an acknowledgement: they were meant for the assistant, and the silence they wait for would never be heard.
- **What is said during the pause is written nowhere.** The log, which kept the transcripts as it always does, no longer does, decided by the maintainer on 2026-12-11: the steps that log words, the transcription, the recognition of the orders and the meaning of the words, ask first whether the words may be written, and an order says only why it failed. The traces, the events and the history take only words handed to the assistant, so none of a pause. An order that ran is logged, and told to the assistant later, as its speaker meant it.
- **The pause ends with the call**, and cannot start before the voice is ready.
- **The listening has its own commands.** `aican listening pause` and `aican listening resume` do from the command line what the phrases do by voice, through the local control ([ADR-046](ADR-046-the-users-programs-drive-the-bridge-on-the-session-bus-and-the-bridge-sets-the-priority-of-what-is-heard.md)); no order that resumes the listening brings a call back, nor the other way round. The maintainer decided so on 2026-12-11.

## Consequences

- Whisper still transcribes what is said during a pause, to hear the phrase that ends it and the orders.
- A pause by voice cuts the reply it is said over, as any words do, and the sentence cut is said again from its start at the resume; a pause from a program freezes it where it is.
- A sentence that holds the phrase among other words reaches the assistant.
- The tools declared on a channel that waits are paused over MPRIS for the length of the pause, as ADR-067 says; `during_pause = "passes"` on `[channels.programs]` keeps the music going.
- A clip cannot be stopped by a direct order during a pause, since none names it yet; it waits with its channel.

## Alternatives considered

- **A route of the semantic router**, as the stop is: a conversation with someone else could pause or resume the listening by its meaning alone.
- **Every order recognised, named or not**: « pause » and « next » are ordinary words of a conversation.
- **A spoken word instead of a sound**: it would wait for Voxtral or be one more sentence to voice, and the sound is heard at once.
- **The sounds on the alarm's channel**, which passes a pause too: the settings may have it wait, and it goes down under the speaker's voice.
- **Stopping the recognition altogether**, with the resume left to a program: the speaker out on a run has only their voice.
