# ADR-054 — The bridge runs an order that names a tool from its accepted sheet, recognised with hassil

**Date**: 2026-11-30
**Status**: proposed, builds on [ADR-036](ADR-036-command-sheets-are-mcp-tool-listings-drawn-up-from-machine-readable-sources-only.md) for the sheets, [ADR-037](ADR-037-a-short-word-cuts-what-the-bridge-plays-unless-it-approves.md) for the stop route, [ADR-038](ADR-038-each-declared-tool-is-accepted-or-refused-in-the-terminal-before-the-voice-session-opens.md) for what was accepted and [ADR-040](ADR-040-an-application-on-d-bus-is-described-by-the-files-it-publishes-and-served-by-the-bridge.md) for D-Bus calls; amended on 2026-12-06 (#322): the recognition of orders is the last text stage before the agent, of the shape of [ADR-034](ADR-034-the-bridge-drops-its-own-sentences-heard-back-in-the-transcripts.md); amended on 2026-12-06 (#329): the grammar is an adapter in a package of its own, built only when a tool follows a standard; amended on 2026-12-09 (#433): an order that ran is confirmed by a short sentence, and an order may name a channel instead of a tool; amended on 2026-12-10: the confirmation says what the order did, one sentence per type of order

## Context

#130: a short order to a running tool, such as « pause », goes through the assistant, which takes a turn and then calls the tool, seconds after the end of the voice (#44). The command sheets of ADR-036 already list, for each accepted tool, what the bridge may run by itself, and `aican-serve-tool` already runs those commands on the session bus.

The maintainer decided on 2026-11-30:

- No spoken confirmation for an order that cannot be undone: naming the tool and a settled turn are enough.
- The basic vocabulary comes from Home Assistant: the templates of `home-assistant-intents`, matched with `hassil`.
- The first version covers D-Bus tools only.
- Success is silent. Amended by the maintainer on 2026-12-09: every order or setting that ran is confirmed by a short sentence of the bridge. A failure goes back to the assistant as the speaker's request, with what failed; the bridge says no failure sentence of its own, whether the tool is not running, the order cannot run, or the call fails.
- An order that names a tool wins over the stop route.
- No code proper to one tool, VLC included.

## Decision

- **The D-Bus calls and their executor belong to the control feature.** `calls.py`, the outcome of a call and the `Bus` port move to the feature's `domain`, `SessionBus` and the reading of accepted commands to its `implementation`, so that `serve_tools` and the new ability `recognize_orders` share them; `serve_tools` is unchanged.
- **An order is recognised two ways, from the accepted sheets only.** First the alias then the title of an accepted D-Bus method without arguments, which needs no table and works for any application. Then a `Grammar` port, whose adapter, a package of its own, runs hassil on the sentences of Home Assistant for the language, kept to the intents of the standard tables, and on the language pack's `[orders]`, which take precedence through hassil's `best_metadata_key`. Each alias is given in the context of the Home Assistant domains of the standards its commands follow, so that a media sentence never names a tool that is not a player. The bridge builds that grammar only when an accepted command of a tool follows a standard: without one, no sentence of the grammar could reach a tool.
- **The standards are data keyed by interface.** One table per standard D-Bus interface maps an intent to a command of that interface and says whether it can be undone, from the standard alone. A command outside every table cannot be undone.
- **The recognition is the last text stage, turn taking decides, the shell runs.** `DirectOrders` is a text stage of the shape of ADR-034, after the filters: words that are no order pass unchanged, and a recognised order, runnable or not, named or not, is its reply. The composition root turns that reply into the verdict that `Transcribed` carries: whether the words are an order, named or not. The stage decides no timing. An order said alone runs once the turn settles, through `RunOrder`; it is never forwarded, so the stop flag of ADR-037 is not raised. A failure comes back as `OrderFailed`, which forwards the words with the reason, carried to the assistant as the `order_failed` attribute of the channel message.

- **An order that ran is confirmed by what it did.** Once the call succeeds, the shell tells turn taking `OrderRan` with what was done, `OrderDone`: the type of the order, the intent of the standard tables or, for a command called by its title, the intent of the standard command it runs, and the channel it aimed at, if any. Turn taking asks `ConfirmOrder` with it, and the bridge says, as an interjection, the sentence of the language pack's `[confirmations]` for that type and that channel, « Musique en pause. », « Alarme arrêtée. », or that type's sentence without a channel, or the pack's general sentence for an order of no known type. The maintainer decided on 2026-12-10 that the confirmation says what was done, one sentence per type of order. Every sentence of `[confirmations]` is voiced in advance with the announcements, so a confirmation costs no synthesis. A type of order brings its sentences as one table of the pack, keyed by its name, with one per channel of the mix it may aim at: a new type, such as speaking louder on the voice's channel (#252), adds its table and needs no other mechanism. A failure is not confirmed; it reaches the assistant as before.
- **An order may name a channel instead of a tool** (#433). The `Grammar` port's vocabulary names the channels an outside program reaches in the words of the language pack's `[channels]`, and an intent heard carries the channel it names; the language pack's `[orders]` gives the sentences that name a channel, for the standard pause and resume and for `stop`, added to Home Assistant's. A sentence that names both a tool and a channel is an order to the tool. It is aimed among the tools declared on the channel, as an order without a name is among the tools that play. For turn taking it is named: it runs once the turn settles and wins over the stop route.

## Consequences

- An order to a running player costs the end of the turn and one D-Bus call instead of a turn of the assistant.
- `hassil` and `home-assistant-intents` become dependencies, both under Apache-2.0, imported only by the hassil adapter, which declares them; a protected contract holds it. The intents are taken at a version older than the delay of `exclude-newer`.
- The Home Assistant intents are named `Hass…`, a word typos does not know.
- Several languages of Home Assistant read « stop <name> » as a pause; the pack's own `stop` sentences win, so the maintainer's meaning holds.
- The words a filter drops never reach the recognition of orders, so the bridge's own sentence « pause » heard back does not pause a player.
- Not yet done: orders without a name, which need to know which players are running and which played last; the `undoable` setting per tool and per command; reloading the sheets while the bridge runs; the end-to-end test with Navidrome.

- An order costs a short sentence of the bridge after it ran, which tells the speaker what was done without a turn of the assistant.
- A language pack holds a sentence per type of order and per channel it may aim at, written whole rather than built from a pattern, so that each language agrees its words, « Musique relancée. » but « Alarme arrêtée. ».

## Alternatives considered

- **One sentence for every order, « C'est fait. »**: the first version; it does not tell a pause from a stop, nor which channel was reached. It stays as the general sentence, for an order of no known type.
- **A sentence built from a pattern and the channel's word, « {channel} en pause »**: it breaks the agreement of the words in most languages of the packs, and a synthesized sentence per tool alias could not be voiced in advance.

- **Running every order at transcription, as ADR-037 cuts.** Set aside for now: an order that cannot be undone must wait for the turn to settle, so that « VLC stop… no, pause » never stops anything; running undoable orders earlier remains possible.
- **A bridge sentence for a failed order.** Set aside by the maintainer: the assistant knows the context and the other tools, so it recovers better than a fixed sentence.
- **Matching titles only, with no grammar.** Set aside: « pause VLC » or « mets VLC en pause » are what people say, and Home Assistant maintains those sentences in every language of the packs.
- **A language model to classify orders.** Set aside, as for the sheets: recognition stays deterministic and local.
