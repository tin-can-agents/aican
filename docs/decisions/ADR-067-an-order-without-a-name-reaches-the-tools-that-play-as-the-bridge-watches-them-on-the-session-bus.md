# ADR-067 — An order without a name reaches the tools that play, as the bridge watches them on the session bus

**Date**: 2026-11-30
**Status**: proposed, builds on [ADR-066](ADR-066-the-bridge-runs-an-order-that-names-a-tool-from-its-accepted-sheet-recognised-with-hassil.md) for direct orders and [ADR-048](ADR-048-a-short-word-cuts-what-the-bridge-plays-unless-it-approves.md) for the stop route

## Context

ADR-066 runs an order that names a tool. #130 also asks for orders said without a name, such as « pause » or « next », and its decisions of 2026-11-30 say:

- Only an order that can be undone may be said without a name.
- An order reaches the players that play, or the one that became active last, as `playerctld` does.
- With no player, or an ambiguous one, the order goes back to the assistant with the reason; the bridge says nothing of its own.
- « stop » said alone keeps its role of today.
- No code proper to one tool.

Every player plays into the same output of the bridge (ADR-046), so the sound cannot tell which one plays. The MPRIS specification publishes `PlaybackStatus` on `org.mpris.MediaPlayer2.Player` and signals its changes with `org.freedesktop.DBus.Properties.PropertiesChanged`. It also says that a player running several instances requests a name below its usual one.

Home Assistant's sentences without a name, such as « pause » or « mets la musique en pause », require the area of the speaker in the context. Some languages read « stop » alone as a pause, while it is also an example of the stop route in their language pack.

## Decision

- **A new ability, `control/watch_tools`, watches the accepted tools on the session bus.** It subscribes to `NameOwnerChanged` with `arg0namespace` set to each tool's destination, so that a name below it, the instance name of MPRIS, is the same tool, then lists the names already there. For each tool that follows a standard activity, it reads the property once the name appears and follows `PropertiesChanged` on the tool's path. The activities are data keyed by interface. The domain keeps, for each name, its owner, its status and the order in which it became active while watched.
- **An unnamed order is recognised by the grammar with the speaker's area in the context**, and only for an intent of the standard tables that can be undone and that an accepted tool follows; anything else is not an order.
- **The standard tables say whom an order reaches**: every active tool, the tools the bridge paused, or the tool that became active last. The call goes to the name the tool is seen under, instance included.
- **Turn taking tells a named order from an unnamed one.** `Transcribed` carries `NAMED`, `UNNAMED` or nothing. An unnamed order runs as a named one does, unless the stop route takes the same words: then they are a stop, as before.
- **A failure reaches the assistant as for a named order**, in `order_failed`.

## Consequences

- An order said without a name reaches the players without a turn of the assistant.
- Words of the stop route never pause a player, in any language.
- The bridge reads `PlaybackStatus` on its own, without it being an accepted command: it is only read.
- A player that does not publish `PlaybackStatus` honestly is missed.
- The bridge does not yet stop a second instance from being launched: a second `launch` of a tool with a declared command makes a new instance, which the watch sees under its instance name.
- Not yet done: the `undoable` setting per tool and per command; a language may lack some of Home Assistant's sentences.

## Alternatives considered

- **Polling `PlaybackStatus` at each order.** Set aside: it cannot tell which player became active last, and costs one call per player before each order.
- **`playerctld`, which keeps the most recent player.** Set aside: it is one more daemon to install, it ranks every MPRIS player and not the accepted tools, and it knows nothing of the tools of other standards.
- **Matching instance names with a rule proper to MPRIS.** Set aside: `arg0namespace` is the D-Bus standard for a name and the names below it, and holds for any tool.
- **Letting an unnamed pause win over the stop route, as a named order does.** Set aside: « stop » alone keeps its role, and an order said without a name has no name to tell it from a stop.
