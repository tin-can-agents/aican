# ADR-012 — Words wait for the speaker's silence before reaching Claude

**Date**: 2026-11-12, amended 2026-12-11 and 2026-12-20
**Status**: accepted; amended on 2026-12-11 (#261): rules of the settings may choose the silence, the settle staying the default rule; amended on 2026-12-20: the settle is named by its section of today, `[end_of_turn]`

## Context

On the run of 2026-11-11, outdoors over 4G, the speaker thought aloud and paused mid-sentence. Smart Turn ([ADR-009](ADR-009-smart-turn-ends-a-sentence-before-the-silence.md)) judged 299 of 329 turns finished, after 0.40 to 0.45 s of silence with `short_pause = 0.4`, and it is confident on French hesitations: 0.90 on « Alors... », 0.95 on « Par exemple, avec le module... ». Raising Smart Turn's threshold would have spared few of the cuts.

Each sentence was pushed to Claude at once, and its acknowledgement played 0.5 s after the transcript unless the speaker spoke again. At least 48 sentences were followed within 6 s by words that continued them, such as « Donc, je voudrais faire... » then « un ticket parmi ceux qui restent le plus facile. ». The speaker went on about 0.9 s after the end of their words, and within about 1.6 s nine times out of ten, measured roughly from the utterance lengths; the acknowledgement fell at about 1.05 s, over the next words. Claude, which answers in about 3 s, also answered the first piece while the speaker said the rest: the 21 interruptions of the run were all the speaker's own voice cutting such a reply.

Voice agent frameworks wait for the same reason: [LiveKit](https://docs.livekit.io/reference/agents/turn-handling-options/) holds a turn between a minimum and a maximum endpointing delay, 0.5 s and 3 s by default, 0.3 s and 2.5 s with its audio turn detector, and can adapt the delay to the pauses of the session.

## Decision

- Transcribed words wait in the turn-taking domain until the speaker has kept silent for a set time, `end_of_turn.settle`, counted from the end of their voice: the listener tells the conversation when the voice of each utterance ended, before transcribing it, so the silence that ending the utterance already took is not waited again. Words said within that silence join them and reach Claude as one message, and Claude's reply waits as well.
- The domain also knows the utterances started and not yet transcribed, so that words still being transcribed when the speaker goes on are held back too.
- A sound dismissed as too short now reaches the conversation as its own event, which carries no moment of voice, so that a noise after a pause can neither hold the words back forever nor delay them. Unlike a transcript filtered as noise, it never resumes a paused reply: a click dismissed while Whisper still transcribes the words that interrupted would resume the reply too early and send those words unmarked, as #24 found.
- **Rules of the settings may choose another silence.** A pure function of the domain, `silence_before_the_end`, decides it from an ordered list of rules, the text of the last words and the probability the turn detector ([ADR-009](ADR-009-smart-turn-ends-a-sentence-before-the-silence.md)) gave their voice. A rule names its silence, and what must hold for it: a probability, a text that ends as a whole sentence does, both or neither. Either the first rule that holds decides, or all of them once they hold together, by the longest of their silences. The settle is the default rule, always there and tried last: with no rule, the settle alone decides, and a list that decides nothing can never leave the words waiting. The rules reload with the settle.
- The acknowledgement plays when the words are pushed, so `end_of_turn.settle` replaces the former acknowledgement delay.
- These rules are scenarios of `tests/features/conversation/domain/turn_taking.feature`; [Diagnose](../diagnose.md) gives the log lines that tell whether the wait is long enough.

## Consequences

- Claude receives whole thoughts, and neither the acknowledgement nor a reply falls in a pause shorter than the wait.
- Every reply comes later than before by the part of the wait not already taken, a stop included, since the stop flag is set when the words are pushed; the acknowledgement comes about as late after the end of the voice as the former delay after the transcript.
- A pause longer than the wait still cuts a thought in two; the log's `joined` and `forwarded` lines tell whether to lengthen it.

## Alternatives considered

- **A faster rule by default**, such as 0.3 s when Smart Turn is confident: measured in #44, 23 % of the pieces judged finished at 0.98 or more are followed by the speaker going on, for a gain of at most 0.5 to 0.7 s on a median of 3.97 s. One is added only after the recorded traces were replayed with it (#260).
- **The default rule in the list, in place of the settle**: a list that can be emptied, or whose rules all fail to hold, then needs a second bound to end the turn, and every existing configuration changes for no gain.
- **Several kinds of rule, one condition each**: a short silence for a sentence both confident and complete, then needs a third level to combine conditions within a rule and rules between them.
- **Delay only the acknowledgement**: leaves Claude answering half a sentence, which caused the interruptions of the run.
- **A higher Smart Turn threshold or a longer short pause**: the model is confident on hesitations, so a higher threshold spares few cuts, and a longer pause delays every turn without covering pauses longer than a second.
- **Hold words that end with an ellipsis or a connecting word longer**: cheap, but Whisper often closes an unfinished sentence with a full stop; it may come on top of this decision once runs show what the fixed wait misses.
- **An adaptive wait, such as LiveKit's dynamic mode**: learns the speaker's pauses, at the cost of state and tuning; a fixed setting comes first, to be measured.
