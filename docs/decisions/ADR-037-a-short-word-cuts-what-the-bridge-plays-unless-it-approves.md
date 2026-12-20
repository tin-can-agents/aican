# ADR-037 — A short word cuts what the bridge plays unless it approves, and the hold music yields to the speaker and to the tools

**Date**: 2026-11-29, amended 2026-12-10, 2026-12-11 and 2026-12-20
**Status**: accepted; amended on 2026-12-10 (#293): the words of a clip heard back are no longer dropped on the text, only cancelled on the sound; amended on 2026-12-11 (#261): a notification of a kind the settings name goes on over the speaker, for a bounded time; amended on 2026-12-20: turn taking no longer stops the hold music for the speaker or the tools' sound, which the mix lowers it under, and is no longer told the tools' sound

## Context

#138 counts, on 2026-11-29 between 16:10 and 17:58, 99 of 444 pieces of speech overlapping a sound of the bridge by more than 0.15 s: 85 the hold music, 11 a reply, 2 an acknowledgement, 1 an announcement. Three defects of turn taking explain them:

- A first piece shorter than the voice that interrupts is transcribed while the bridge plays; `_interrupt` then began with `if state.hearing: return`, so no later voice cut anything until the words were forwarded.
- A voice that cut a reply left a wait for the hold music scheduled, and that wait started the music without looking at the speaker, nor at the music already playing: about 14 s of music over six pieces of speech, and the music started twice in a row.
- Acknowledgements, announcements and the warning that the voice is lost were played by the conversation's shell without turn taking knowing it: the voice never cut them, and the reply's planned end, which times the echo filter of [ADR-034](ADR-034-the-text-stages-before-the-agent-share-one-shape-and-none-of-them-filters-the-bridges-own-words.md) and the hold music, left them out.

The maintainer decided, to be reassessed with use on 2026-11-30: while the bridge talks or plays, a short word of approval, such as « oui », « hm » or « d'accord », does not cut; any other short word cuts; a long sentence always cuts; the hold music does not play while the sound of a tool ([ADR-035](ADR-035-the-sound-of-the-users-tools-comes-back-through-an-output-the-bridge-creates-and-goes-down-under-every-voice.md)) plays, and fades when a tool starts to sound.

## Decision

- **A long sentence cuts at voice detection, a short word at its transcription.** A short word never lasts long enough to interrupt, so its words are known only once Whisper has transcribed them. `Transcribed` now carries its moment, whether it stops and whether it approves, and turn taking decides from them; the rules are scenarios of turn taking.
- **Approval is a list per language, decided outside the router.** The words of approval are a list in each language's pack. The domain only receives the verdict; the entry point computes it, outside the router, so that no threshold of the router decides whether the voice is cut.
- **The hold music yields in the mix, not in turn taking.** Turn taking stops the hold music only when the assistant is done, or on a cut, never for the speaker's voice, a short word or the tools' sound: the mix lowers it under the speaker and under every channel above it, the tools' sound of ADR-035 included, and brings it back up from where it was. Turn taking is not told the tools' sound.
- **The clips the shell plays are told back.** After it plays an acknowledgement, an announcement or the warning, the shell steps turn taking at once with `Interjected`, the clip's length and moment, before any other event, so that turn taking times what follows after it.
- **Only words cut a clip, never the voice alone.** Without headphones a clip comes back to the microphone and is detected as voice before it is transcribed; cut then, it would cut itself, and nothing could resume it as a reply is resumed. Its echo is taken out of the sound before voice detection, as far as the cancellation of the echo can, so words that cut a clip are taken for the speaker's. The voice that cuts a reply waiting behind an acknowledgement stops the acknowledgement with it; on 2026-12-11 the maintainer decided that a noise then plays the acknowledgement again from its start, before the reply it resumes, so that an acknowledgement follows the interruption rules of the voice.
- **A notification may be uninterruptible, for a bounded time.** The settings name the kinds of notification whose sentence the speaker cannot cut, such as an alarm or a warning before an irreversible action, and the time they cannot cut it for, always bounded and counted from its start. The mix keeps that part of the sound when the voice is stopped, and drops the rest: it alone knows, to the sample, what was played, so no timer has to run beside it. Turn taking computes what the cut leaves, so that what follows waits for it. The speaker's words are heard, transcribed and forwarded meanwhile as usual. A program of the user that cuts the bridge off drops the channel whole, that part included.

## Consequences

- A short word other than approval cuts later than a voice: once it has been transcribed, after the end of turn, which can be longer when Smart Turn judges the word unfinished, as « ou alors… » or « attends… » may be.
- A word of approval transcribed wrong, such as « oui » heard as « non », cuts the voice; a word of approval held long enough to interrupt cuts it too, since voice detection knows no words.
- A word of approval still reaches Claude as words, as before. Whether such words should reach Claude at all was not decided; they still do.
- An acknowledgement lasts about a second, so it is mostly over before the words that would cut it are transcribed: in practice the speaker's voice still plays over most acknowledgements. Only echo cancellation on the audio (#35) would let the voice alone cut them safely.
- The hold music goes down under the tools' sound rather than playing over it at its full level.

## Alternatives considered

- **Cutting on every short word, approval included**: the speaker could no longer say « hm » while listening; set aside by the maintainer.
- **Never cutting on a short word, as before but for the stop**: the defect of #138, words such as « non » or « attends » playing on under the voice.
- **Deciding approval with a route of the router**: its scores on one or two words are close to its threshold for unrelated words, so a list is more predictable for a choice that cuts the voice.
- **Cutting the clips at voice detection**, as the replies: they would cut themselves on their own echo without headphones, and a clip cut is not resumed.
- **Turning off the hearing guard without looking at what sounds**: a reply arriving after a cut, still held for the speaker, would have been cut and dropped by the speaker going on.
- **Stopping the voice, then playing again what an uninterruptible phrase still held**: turn taking knows when a sound was planned, not what was heard, so the seam would repeat or skip a piece of a word.
- **Letting the program, or the agent, flag each phrase**: any program could then talk over the speaker; the kind it names stays its only choice.
- **Turn taking stopping the hold music while a tool sounds**, told each sound by the relay at a bounded rate and starting it again after a quiet time: two rules for one kind of sound, and the music lost from where it was on each stop.
