# ADR-055 — An order without a name reaches the tools that play, as the bridge watches them on the session bus

**Date**: 2026-11-30, amended 2026-12-20
**Status**: accepted, builds on [ADR-054](ADR-054-the-bridge-runs-an-order-that-names-a-tool-from-its-accepted-sheet-recognised-with-hassil.md) for direct orders and [ADR-037](ADR-037-a-short-word-cuts-what-the-bridge-plays-unless-it-approves.md) for the stop route; amended on 2026-12-09 (#433): an order aimed at a channel reaches the tools declared on it; amended on 2026-12-09 (#252): the voice's channel takes orders aimed at a channel too, carried out by the mix; amended on 2026-12-10 (#385): a pause or a play that names a tool counts in what the bridge paused; amended on 2026-12-11 (#418): the assistant is told of an order that ran with the speaker's next words; amended on 2026-12-11 (#310): whether an order can be undone depends on what the tool accepts and declares; amended on 2026-12-20: a tool runs once, so a second launch makes no new instance

## Context

ADR-054 runs an order that names a tool. #130 also asks for orders said without a name, such as « pause » or « next », and its decisions of 2026-11-30 say:

- Only an order that can be undone may be said without a name.
- An order reaches the players that play, or the one that became active last, as `playerctld` does.
- With no player, or an ambiguous one, the order goes back to the assistant with the reason; the bridge says nothing of its own.
- « stop » said alone keeps its role of today.
- No code proper to one tool.

Every player plays into the same output of the bridge (ADR-035), so the sound cannot tell which one plays. The MPRIS specification publishes `PlaybackStatus` on `org.mpris.MediaPlayer2.Player` and signals its changes with `org.freedesktop.DBus.Properties.PropertiesChanged`. It also says that a player running several instances requests a name below its usual one.

Home Assistant's sentences without a name, such as « pause » or « mets la musique en pause », require the area of the speaker in the context. Some languages read « stop » alone as a pause, while it is also an example of the stop route in their language pack.

## Decision

- **A new ability, `control/watch_tools`, watches the accepted tools on the session bus.** It subscribes to `NameOwnerChanged` with `arg0namespace` set to each tool's destination, so that a name below it, the instance name of MPRIS, is the same tool, then lists the names already there. For each tool that follows a standard activity, it reads the property once the name appears and follows `PropertiesChanged` on the tool's path. The activities are data keyed by interface. Since 2026-12-11 (#379) the tool watch adapter holds all that: the names, their owners, the activities and MPRIS's `PlaybackStatus`. It tells the core, without naming D-Bus, the tool that appeared under a name and whether that name is the one the tool declares, the name that left and the one that plays or no longer does, and the domain of the core keeps the order in which each became active while watched.
- **An unnamed order is recognised by the grammar with the speaker's area in the context**, and only for an intent of the standard tables that an accepted tool follows and can undo, as ADR-054 says; anything else is not an order. An unnamed order that reaches a tool which cannot undo it does not run there, and its reason reaches the assistant. The hush of a channel is no order said, so it pauses a tool whatever undoes it.
- **The standard tables say whom an order reaches**: every active tool, the tools the bridge paused, or the tool that became active last. The call goes to the name the tool is seen under, instance included.
- **A pause or a play that names a tool counts in what the bridge paused** (#385). Once it succeeds, a named pause adds the tool to the tools the bridge paused and a named play removes it, as an unnamed one does, so that « mets musique en pause » then « reprends » plays it again. The named call goes to the destination of the sheet while the bridge remembers the names a tool is seen under: the name remembered is the declared one when the watch sees it, since the call reached that name alone; otherwise the names below it, by the D-Bus namespace rule the watch already follows. Another instance below a destination that runs is left alone, so that a resume never plays an instance the person paused, and nothing is proper to one tool.
- **Turn taking tells a named order from an unnamed one.** `Transcribed` carries `NAMED`, `UNNAMED` or nothing. An unnamed order runs as a named one does, unless the stop route takes the same words: then they are a stop, as before.
- **A failure reaches the assistant as for a named order**, in a note before its words, and an order that ran is told to it with the speaker's next words, as for a named one (#418).
- **An order aimed at a channel reaches the tools declared on it** (#433, decided by the maintainer on 2026-11-30 and 2026-12-09). It is aimed as an unnamed order is, among the tools declared on that channel only: « pause la musique » pauses every tool of the programs' channel that plays, a resume plays again those the bridge paused, next and the volume go to the one that became active last. An order that needs a name, such as `stop`, reaches every active tool of the channel: the channel stands for the name, so « arrête l'alarme » stops the tools of the alarm channel that play. The tools a voice order paused are remembered apart from those the mix paused when it hushed a channel, so that neither resumes the other's. One mechanism serves the hush of the mix and the orders said: the standard tables, kept to the tools of one channel.
- **The voice's channel takes orders aimed at a channel too** (#252). Speaking louder or softer aims at the voice's channel, the bridge's own, on which no tool is declared: the order is aimed and recognised as any order aimed at a channel, and carried out by the mix through the port `Levels` instead of the standard tables, since it moves a level of the bridge rather than a tool.

## Consequences

- An order said without a name reaches the players without a turn of the assistant.
- Words of the stop route never pause a player, in any language.
- The bridge reads `PlaybackStatus` on its own, without it being an accepted command: it is only read.
- A player that does not publish `PlaybackStatus` honestly is missed.
- An order without a name never reaches a program or an MCP server, which nothing watches, even when its `orders` table declares it (#311).
- A tool runs once: a second `launch` makes no new instance and opens its targets in the one that runs. An instance the person starts outside the bridge is still seen under its instance name.
- A language may lack some of Home Assistant's sentences.

## Alternatives considered

- **Polling `PlaybackStatus` at each order.** Set aside: it cannot tell which player became active last, and costs one call per player before each order.
- **`playerctld`, which keeps the most recent player.** Set aside: it is one more daemon to install, it ranks every MPRIS player and not the accepted tools, and it knows nothing of the tools of other standards.
- **Matching instance names with a rule proper to MPRIS.** Set aside: `arg0namespace` is the D-Bus standard for a name and the names below it, and holds for any tool.
- **Letting an unnamed pause win over the stop route, as a named order does.** Set aside: « stop » alone keeps its role, and an order said without a name has no name to tell it from a stop.
