# ADR-053 — Every sound below the voice goes down by its priority in the mix, and pauses at nothing

**Date**: 2026-11-30
**Status**: proposed, amends [ADR-030](ADR-030-the-transport-pulls-what-it-sends-from-one-player.md) and [ADR-035](ADR-035-the-sound-of-the-users-tools-comes-back-through-an-output-the-bridge-creates-and-goes-down-under-every-voice.md) for how the layers meet and what stopping drops, [ADR-032](ADR-032-claude-plays-clips-streamed-from-a-list-of-directories.md) for the layer of the clips and the speaker's voice over them, [ADR-037](ADR-037-a-short-word-cuts-what-the-bridge-plays-unless-it-approves.md) and [ADR-046](ADR-046-the-users-programs-drive-the-bridge-on-the-session-bus-and-the-bridge-sets-the-priority-of-what-is-heard.md) for the hold music, and [ADR-044](ADR-044-hold-music-from-a-live-stream-or-a-subsonic-server-falls-silent-when-they-fail.md) for how far ahead the hold music is read

## Context

#223: each sound below the voice followed its own rule. The sound of the user's tools went down under every voice and came back up, in the mix ([ADR-035](ADR-035-the-sound-of-the-users-tools-comes-back-through-an-output-the-bridge-creates-and-goes-down-under-every-voice.md)). The hold music did not: turn taking stopped it when the speaker talked, when a reply, an announcement or a notification played, or when a tool sounded, and started it again after a wait ([ADR-037](ADR-037-a-short-word-cuts-what-the-bridge-plays-unless-it-approves.md)). A clip asked with `play` shared the voice's layer ([ADR-032](ADR-032-claude-plays-clips-streamed-from-a-list-of-directories.md)), so nothing told it from the voice. [ADR-046](ADR-046-the-users-programs-drive-the-bridge-on-the-session-bus-and-the-bridge-sets-the-priority-of-what-is-heard.md) already ranks the hold music with the tools' sound, as a low priority that goes down under the voices and back up, but only the tools' sound did. At nothing, the tools' sound went on unheard, so a track the user played went on and was lost (#120).

The maintainer decided on 2026-11-30:

- Every sound of a lower priority than the voice behaves the same way: it goes down when someone speaks, fades to nothing, and comes back up after a quiet time. The hold music is no longer stopped and started again for a voice, a clip or a tool.
- One generic rule, in the domain of the mixer; each source only declares its priority, with no code proper to a source or to a tool.
- The order: the voices, the speaker's and the assistant's, then a clip explicitly asked with `play`, then the sound of the user's tools, then the hold music, which gives way to the tools' sound and falls silent for it.
- A clip asked takes the whole place: the sounds below it go to nothing, and the assistant does not speak over it. If the speaker talks, the clip pauses and resumes where it was; « stop » stops it.
- At nothing, a sound that can resume is paused and resumes where it was; a live stream goes on unheard.
- Levels and durations are settings reloaded while the bridge runs, common to the low priorities, as linear levels; keys that move are refused with a message naming what replaced them, as ADR-032 does.

Not decided, applied as recommended and left to the maintainer: the acknowledgements, announcements and notifications keep the priority of the voice; the hold music still stops when the assistant is done and on a cut; no table of exceptions per source; no loudness normalisation.

Game and mobile audio engines solve the same problem with the same words: a bus per kind of sound, a priority per bus, ducking of a lower bus while a higher one sounds (Wwise's auto-ducking, FMOD's sidechain), and a sound pushed to nothing that is either paused or kept « virtual », its position moving on unheard (Wwise's virtual voices, Android's audio focus, whose `AUDIOFOCUS_LOSS_TRANSIENT_CAN_DUCK` lowers and whose transient loss pauses). The mix borrows the words, not a library.

## Decision

- **A bus per layer, declaring its priority and how it flows.** The mix of the `mix` ability has one `Bus` per layer, in one table of its domain: the voice, which carries the assistant's voice, the acknowledgements, the announcements and the notifications; a clip asked; the tools' sound; the hold music, in that order of priority. Its flow says how its sound meets time: `IN_TURN`, the voice and the clip, which follow each other in the order turn taking gives and wait for one another; `AT_ONCE`, the hold music, which plays as soon as it is queued and that nothing waits for; `LIVE`, the tools' sound, which plays at once, holds only its latest sound and goes on whatever happens. No rule names a layer: adding one is a line of the table.
- **One rule moves every layer below the top.** Every layer below the highest priority goes down while a layer of a higher priority has sound due, or while the speaker talks, who counts as the voice, and comes back up once they have all been quiet. The curve is ADR-035's, now in `[ducking]` and common to every layer below the voice. A layer in turn below the top, the clip, drops straight to nothing, and so pauses as soon as the speaker talks. A layer in turn never goes down under another layer in turn: it only follows it, as its turn says, and they never sound together. Each layer keeps its own level. The rule is written as Gherkin scenarios of the mix's domain.
- **At nothing, a sound that can resume pauses; a live one goes on unheard.** A layer at nothing whose flow is not live does not move on once its sound is due; when it is in turn, the whole turn waits with it. A sound in turn still waiting for its turn is not paused, and holds back nothing. A live layer moves on at nothing, as before.
- **Stopping drops a layer, or the whole turn.** A channel stops its own layer; stopping a layer in turn drops every layer in turn, so the conversation's stop no longer drops the hold music nor the tools' sound.
- **A clip plays on its own layer.** Turn taking marks each `Play` of a recording as a clip, and the conversation plays it through a channel of the clip's layer. It still takes its turn in the reply as ADR-032 says, and the speaker's voice over it pauses it rather than cutting it.
- **The mix tells when what plays in turn pauses and resumes.** The player tells the entry point each time a layer in turn with sound left reaches nothing or leaves it, which turn taking receives as `PlaybackPaused` and `PlaybackResumed`, and moves the ends it planned by as long as the pause. The mix is the only one to know when a clip really pauses and rises; turn taking does not guess it from the speaker's voice.
- **The hold music is only stopped when the assistant is done, or on a cut.** Turn taking no longer stops it for a voice, a short word, an announcement, a notification or the tools' sound: `ToolsSounded`, the relay's telling of each sound and the quiet time of ADR-037 are removed, and so is the moment of `HoldLasted`, which only served them.
- **The hold music reads only as far as it is heard.** It is paced by its layer, through `queued`, which its `Speaker` port gains with `stop`, so a hold paused at nothing reads nothing more and plays on from where it was, while a live audio keeps being read and dropped so that it stays live.
- **The settings move.** The levels and durations of the curve leave `[tool_sound]` for `[ducking]`; a config that still sets them under `[tool_sound]` stops the start with a message that names the new key.

## Consequences

- The hold music plays under a reply as the tools' sound does: a reply of a few seconds is heard over music at a small part of its volume, and the music comes back up if the assistant still works.
- A clip asked lowers the tools' sound and the hold music to nothing, and the assistant's next sentence waits for its end, as it did on the voice's layer.
- A clip asked while an announcement or a reply still plays waits for its end at its full level, then plays; a reply sent during a clip plays after it. Had the voice lowered the clip waiting for it, the clip paused at nothing would have held back the voice, which kept it at nothing, and neither would have played on (#427).
- The speaker's voice over a clip no longer cuts it, as ADR-032 said, and a noise no longer plays it again from its start. Words said over a clip reach the assistant, whose answer waits for the end of the clip.
- A clip paused by a sound the bridge keeps taking for the speaker's voice, such as loudspeakers in the room, stays paused until a stop.
- The tools' sound still goes on unheard at nothing: pausing the player over MPRIS needs the stream heard on the bridge's output tied to the bus name of the player that plays it, left to a later change of #223.
- Every layer below the voice is ramped in pure Python on each frame where its level moves; a layer at full level is summed as it is.
- `math` is no longer imported by any domain, so it leaves the reviewed modules of `DOMAIN_STANDARD_LIBRARY`.

## Alternatives considered

- **A table of exceptions per source**, such as a hold music that only goes down under a voice: the rule would again depend on the source, which the maintainer decided against.
- **Levels in decibels**: the settings and the existing ramps are linear; the maintainer asked for linear levels.
- **Deriving the flow from the priority alone**: the voice and the clip, which follow each other, sit above the tools' sound, which nothing waits for, and below no layer that would separate them, so no threshold of priority tells a sound in turn from one at once without naming a layer.
- **Stopping and restarting the hold music in turn taking, as ADR-037 did**, with the mix ducking only the tools: two rules for one kind of sound, and the music lost from where it was on each stop.
- **A clip that goes down and fades like the other layers**, pausing only at nothing: one curve for every layer, but a clip under a few seconds of the speaker's words would move on, half heard, and resume far from where they began.
- **Turn taking estimating the pause from the speaker's voice**, from the voice started to the sentence ended plus the quiet time: no event from the mix, but turn taking would duplicate the ducking settings and miss the drop and the rise; the mix knows when the clip moves.
- **A virtual sound for every layer at nothing**, its position moving on unheard as Wwise's virtual voices do: a clip or a track paused under the speaker would lose what was said meanwhile, which the maintainer decided against for a sound that can resume.
- **A pacing of the hold music by the clock, as before**, with the mix dropping what a paused layer receives: the music would skip what was queued while it was paused, and a file could no longer resume where it was.
