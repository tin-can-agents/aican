# ADR-081 — The bridge sleeps when nobody is there, by starting its process again

**Date**: 2026-12-11, amended 2026-12-20
**Status**: proposed; amended on 2026-12-20: the restart delay of the unit is left to the unit file

## Context

The bridge is a service that runs all the time ([ADR-074](ADR-074-the-bridge-is-a-service-launched-as-the-packages-of-its-adapters-declare.md)), and it held its engines, the speech server and the agent all the time too: most of the graphics card, over a gigabyte of memory. The maintainer decided on 2026-12-08 (#414) that it sleeps while nobody talks to it, and wakes when a communication starts, with no wake phrase.

Unloading an engine inside the process does not give everything back: the CUDA context Whisper opened stays until the process ends, and so does the memory of the libraries loaded.

## Decision

- **A pure domain decides.** The `standby` feature takes arrivals, departures, the orders of the person at the machine, the work of the agent, a change of transport and the goodbye, and orders to wake, to call a new agent, to leave, to wait for the grace delay or to sleep. It is told by the entry points and knows neither the transport nor the conversation.
- **Asleep, the bridge holds its transport alone**, and reads who arrives and leaves. It starts asleep.
- **A transport says whether it tells presence**, through the capability `tells_presence`, and a change of transport tells the domain the new one's. One that does is kept open. One that does not, such as the microphone and speakers of the machine, is closed while the bridge sleeps, so that the microphone is not captured; `aican session start` is then the only thing that wakes it, and the seconds without a word stand for a departure.
- **`aican session start` and `aican session stop` reach the bridge by a signal**, SIGUSR1 and SIGUSR2, through the PID file, as `aican settings reload` does with SIGHUP. They work with every transport: the first also calls again after a goodbye, the second ends the conversation as a goodbye does. The maintainer decided on 2026-12-11 that `aican session start` is the only command that brings a call back, asleep or not; resuming the listening is another order ([ADR-080](ADR-080-the-listening-pauses-and-resumes-by-voice-and-on-the-session-bus.md)).
- **The grace delay starts once nobody is there and no work runs**, neither a turn of the agent nor one of its agents. Leaving without a word cuts no work.
- **A confirmed goodbye puts the bridge to sleep at once**, whoever is still there and whatever the grace delay: the speaker said yes to ending the session, so nothing is left to wait for. The line tells the domain so, apart from a hang-up, which `aican session stop` and leaving the call still bring and which waits as before. The maintainer decided so on 2026-12-14.
- **To sleep, the bridge closes everything, then replaces its process by a new one**, launched as `aican service run` launches it ([ADR-074](ADR-074-the-bridge-is-a-service-launched-as-the-packages-of-its-adapters-declare.md)): the same process for systemd, with nothing of the old one in memory. The launches are computed again from the settings file as it is then, so that a reload that chose an adapter launched another way takes effect at the next sleep; settings that choose no adapter end the bridge instead. The agent is quit without closing its session, which the next wake reloads, unless a goodbye had closed it. The transport reconnects, while nobody is there to notice.
- **Who was there when the bridge fell asleep crosses into the new process**, in the variable `AICAN_ASLEEP_AMONG` of its environment, and the domain starts asleep with them there. A transport announces on connect everyone it sees, which the domain could not tell from an arrival: someone a confirmed goodbye left in the call would wake the new process at once. Only someone who joins afterwards, or `aican session start`, wakes it.
- **A reload that changes the transport while the bridge sleeps starts it again at once**, the same way: nobody is there, nothing but the transport is loaded, and the new transport may need another launch. A reload that keeps the transport leaves it asleep.
- **Ending a conversation while work runs is confirmed.** Turn taking holds the end, has the bridge ask aloud whether to stop everything, and tells the agent so; asked again, by the agent or by the person, the end is taken.
- **The notice of the wake is the recording kept in the cache of the voice**, sent on the transport before any engine is loaded. The speech adapter is opened first, since it holds that cache and starts its server.
- **A call scheduled ahead (#126) comes as one more event of the domain**, which wakes the bridge and holds the grace delay.
- **A signal is sent only to a process that handles it.** These two kill a process that does not, such as a bridge still running from before they existed: the command first reads the signals its process catches, `SigCgt` in `/proc/<pid>/status`, and sends nothing otherwise.

## Consequences

- Asleep, the bridge takes about 100 MB of memory, instead of 1,100 MB, and no memory of the graphics card; waking takes the time its engines and the speech server take to load.
- The local control is off while the bridge sleeps: a program that has a notification said then gets an error.
- A message or a sound sent in the second the process takes to start again is lost; someone who arrives then is seen once the transport is back.
- Someone who stays in the call after `aican session stop` keeps the bridge awake; after a confirmed goodbye, the bridge sleeps though they stay. They leave and come back, or run `aican session start`, to talk again.
- After a confirmed goodbye, the order to resume the conversation by voice ([ADR-054](ADR-054-the-bridge-runs-an-order-that-names-a-tool-from-its-accepted-sheet-recognised-with-hassil.md)) can no longer be heard: the bridge sleeps and hears nothing.
- A first wake, before the voice ever spoke, has no recording to play.
- Someone who was there when the bridge fell asleep, then left and came back while its process started again, is taken as never having left: they leave and come back once more, or run `aican session start`.

## Alternatives considered

- **Unloading the engines in the process.** It depends on every library giving back what it took, and the CUDA context is never given back.
- **The engines in a process of their own**, started at each wake: every port would be crossed by a protocol between processes.
- **Starting the same command again, with `execv` and the environment it inherited.** An adapter chosen by a reload would not be launched as its package declares until the bridge is started by hand.
- **Ending the process and letting systemd start it again.** It waits the unit's restart delay and counts the starts against its limit, and a bridge run in a terminal would not come back.
- **A transport that tells who is present on connect apart from who joins**, rather than carrying who was there: every adapter of the transport contract would change, for a distinction only the standby needs.
- **A request on the session bus for `aican session`**: the local control that would serve it is an adapter one may turn off.
- **The presence of the machine's user defined in the PipeWire adapter**, told of the orders by the core: the adapter would need to know whether someone speaks, which only the core hears.
