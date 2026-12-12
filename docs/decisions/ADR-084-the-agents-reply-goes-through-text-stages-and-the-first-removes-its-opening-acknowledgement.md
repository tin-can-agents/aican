# ADR-084 — The agent's reply goes through text stages, and the first removes its opening acknowledgement

**Date**: 2026-12-11
**Status**: accepted

## Context

The router acknowledges every message at once, in the bridge's voice, before the agent answers ([ADR-010](ADR-010-semantic-routing-chooses-the-acknowledgement-and-detects-a-stop.md)). The instructions of every language pack tell the agent so, and ask it to go straight to the content. It does not always do it: in the bridge's own log, 67 of 577 replies opened with an acknowledgement followed by a punctuation mark, « D'accord, », « Tu as raison, », « Compris. », « C'est noté, », « Entendu, », « Parfait, »; none was only an acknowledgement. The speaker then hears two acknowledgements in a row, the router's and the agent's.

The words heard already cross a chain of text stages before the agent, of one shape ([ADR-034](ADR-034-the-text-stages-before-the-agent-share-one-shape-and-none-of-them-filters-the-bridges-own-words.md)): the hallucination filter, then the direct orders. The text the agent says had only a fixed cleaning: its Markdown read as plain text, then cut into sentences, in `relay_updates`, the one place where a reply becomes sentences. [ADR-064](ADR-064-the-pipeline-is-the-structure-of-the-bridge.md) named the stages after the agent but held there only the synthesis and the effects of its channel.

The maintainer studied the options on 2026-12-11 and took the decisions below.

## Decision

- **The agent's reply goes through a chain of text stages, the mirror of the chain before the agent.** A stage is the `TextStage` protocol of the speaking feature's domain, the feature that stands for the stages after the agent: it takes the text and gives it back, changed or not, or a `Trimmed`, a frozen value naming what it kept, what it removed and why. `through` runs the stages in order and returns the final text with every trim. A trim that would leave nothing, or only spaces, is set aside, so that the chain never silences a whole reply. Features never import each other, so the protocol is the speaking feature's own, of the same shape as the one of understanding, as ADR-034 already decided for the stages before the agent.
- **The chain is fixed, in the composition root, and fed by the language pack.** `reply_stages` in the entry points of speaking builds it from the pack, and the pipeline carries it in its piece after the agent, as it carries the stages before the agent in the piece before it. The stages are pure functions of the domain, given their data by the pack; they are no adapters of a port and no list read from the settings, which ADR-034 and ADR-064 already set aside.
- **It runs on the agent's replies only, in `relay_updates`.** Its order is fixed: the Markdown read as plain text, then the stages, then the cut into sentences. The shell logs each trim at the info level, such as `opening acknowledgement removed from the agent's reply: 'D'accord,'`. The goodbye of `end_session` and the label of a clip take that path too, and so do the sentences of the pack the assistant adapter relays as replies: the stage of today leaves them as they are.
- **What it does not touch.** The router's acknowledgements, the fixed sentences of the packs (the greeting, the voice ready, the work running, the question that ends a session…), the announcements and the confirmations of orders, which are voiced once and cached by their exact sentence, and the D-Bus notifications take other paths and never go through the chain. No field tells where a reply comes from: none is needed while no stage could change a sentence of the pack, and one is added when a stage could.
- **The first stage removes an opening acknowledgement.** `without_opening` takes two lists of each language pack, both required, so that a new language declares them and adding a language stays a change of data: `reply_openings`, plain phrases and never patterns, such as « d'accord », « compris », « tu as raison », « c'est noté », « oui », and `reply_conjunctions`, the coordinating conjunctions, such as « et », « mais », « donc ». After the spaces and the inverted marks `¡` and `¿` that open the reply, it looks for a phrase of the list, whatever its case, with the straight and the typographic apostrophe taken alike. It removes it only when a comma, a full stop, an exclamation mark, a colon, a semicolon, an em or en dash, the Arabic comma or the danda follows it at once, with that punctuation and the spaces after it; then, when the next word is a listed conjunction, « mais » included, it removes that word too, so that « Tu as raison, mais je ne suis pas d'accord » becomes « Je ne suis pas d'accord ». It capitalises the first letter of what remains, which a script without case leaves as it is, and does all this once. A phrase followed by anything else, such as « Tu as raison de le remarquer, mais… », is never touched, and a reply that is only an acknowledgement, a lone « Oui. » included, is kept whole. The stage runs on every reply, whether the router's acknowledgement played in that turn or not.

## Consequences

- The speaker hears the router's acknowledgement, then the content of the reply, without a second acknowledgement from the agent.
- A reply that agrees in its first word loses it: « Oui, je t'entends. » is said « Je t'entends. », and « Tu as raison, mais… » is said without its concession. The maintainer chose these lists knowing it; the log line tells each removal, and a phrase taken out of the pack stops it.
- French typography, which puts a space before `!`, `:` and `;`, keeps « Parfait ! » at the head of a reply: the stage only removes a phrase followed at once by its punctuation.
- Every language pack declares both lists. The French one is measured on the bridge's log; the lists of Arabic, Hindi and Dutch await review by a speaker.
- A new text stage after the agent is one pure function of the speaking domain and one place in `reply_stages`; neither the relay nor turn taking changes.
- The pipeline's piece after the agent now holds these text stages before the synthesis and the effects of its channel, as ADR-064 says.

## Alternatives considered

- **One function in the cleaning of the text, without a chain**: it removes the acknowledgement as well, but the next stage after the agent would change the cleaning again, where the stages before the agent already have their shape and their place.
- **A port with one package per stage**, like the bricks of the voice chain: a stage is a pure function on text with its data in the pack, and has no engine, no lifecycle and no settings to hide behind a port.
- **Refusing the reply with a message, so that the agent writes it again** without its acknowledgement: it costs a round trip of the agent, about 4 s on each such reply, for a change the bridge can make on the text.
- **A field on each chunk telling where it comes from**, so that the sentences of the pack skip the chain: no stage of today changes them, and the field is added when one could.
- **The notifications and the fixed sentences of the packs through the chain**: they are written by the bridge, in the words the maintainer chose, and the fixed ones are cached by their exact sentence.
- **Running the stage only when the router's acknowledgement played in that turn**: it needs a path from turn taking back to the relay, which carries the agent's replies one way only, and the agent's acknowledgement is just as redundant in a turn the router did not acknowledge, since its instructions ask for none.
