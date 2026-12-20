# ADR-064 — The pipeline is the structure of the bridge

**Date**: 2026-12-07, amended 2026-12-11 and 2026-12-20
**Status**: accepted; amended on 2026-12-11: the stages after the agent begin with text stages on each reply; amended on 2026-12-20: the history of the conversations is a side channel, and standby a feature around the pipeline

## Context

[ADR-027](ADR-027-every-brick-of-the-voice-chain-is-swappable-behind-a-port.md) put every brick of the voice chain behind a port, and [ADR-063](ADR-063-each-port-has-a-contract-package-and-adapters-are-packages-found-through-their-entry-points.md) moved each adapter into a package of its own, found by its name, which owns its lifecycle and its section of the settings. What was left in the core was one long function, `converse`, which entered each adapter, wired each consumer to it and started each task in turn, so that nothing in the code said which structure the bridge keeps whatever its adapters.

#242 named that structure: a transport, where the sound comes from and goes back to; the audio input; the stages before the agent; the call to the agent; the stages after it; the audio output, back to the transport. Its decisions of 2026-12-03 added what a straight line leaves out: the sound played is the reference the input needs to cancel its echo, so the pipeline is a loop; turn taking is its conductor, a pure decision on timing that receives every event and is no stage (Q6); the inline text stages before the agent share one shape, while the acknowledgement and the stop run beside the agent (Q7); and the code stays organised by ability, with the correspondence between abilities and pieces of the pipeline written in the documentation (Q8).

## Decision

- **The pipeline is the one structure the bridge knows.** Its pieces are the transport, the audio in, the stages before the agent, the agent, the stages after the agent and the audio out, and the reference loop from the audio out back to the audio in. The bridge knows these pieces and how they chain; each piece is reached through ports, and what is behind a port belongs to its adapter.
- **`converse` only assembles it**, in three steps. It enters the adapters the settings choose, each through the factory of its port, in one `AsyncExitStack`, in the order that starts the slowest first; it composes the pieces from the ports it entered, in the pipeline's order, closing the reference loop when it builds the player; then it starts the tasks of each piece and attaches the rest. What each piece is made of, and how a reload rebuilds it, sits in the folder of the entry points that wires it ([ADR-005](ADR-005-features-and-abilities-on-a-hexagonal-core.md)), tested like the rest; only the assembly itself is left to a real run. The reload reaches each adapter through the same pieces, behind the generic switch of [ADR-047](ADR-047-a-reload-rebuilds-the-voice-the-music-and-the-files-between-turns.md).
- **The assembly finds no adapter itself.** The factory of a port, in the entry point of that port, is the only code that looks an adapter up by its name; the module that assembles the pipeline and those it is split into import no discovery, no lookup and no module of the core that imports the library of a tool, which a test of the architecture checks.
- **Turn taking conducts the pipeline**, as [ADR-047](ADR-047-a-reload-rebuilds-the-voice-the-music-and-the-files-between-turns.md) keeps it: it decides when to voice, cut, play the hold music or take a rebuild, and is not one of the pieces.
- **Beside the pipeline, two kinds of attachments.** The side producers feed the audio out through the player's layers: the hold music, the startup music, the sound of the user's tools, the acknowledgements, the announcements and the notifications ([ADR-053](ADR-053-every-sound-below-the-voice-goes-down-by-its-priority-in-the-mix-and-pauses-at-nothing.md)). The side channels cross the pipeline instead of sitting on it: the telemetry, the recording, which taps the audio in and the reference, the history of the conversations, which follows the agent's updates, the local orders and the tool watch, and the lifecycle of the voice; they attach through ports or through the events of the bus, never by being called from inside a stage.
- **The code stays organised by ability**, not by piece. [Architecture](../architecture.md) gives the correspondence: hearing for the audio in, understanding for the stages before the agent, speaking for the stages after the agent, their text stages included, and the audio out, conversation for turn taking and the agent's port, control, recording and history beside the pipeline, and standby, which decides when the bridge sleeps and wakes, around it.

## Consequences

- Reading `converse` gives the structure of the bridge in the order the sound travels; a new adapter changes its port's factory and its package, never the assembly.
- A new piece of the pipeline, or a side channel, is a decision of its own, and the diagrams of the documentation change with it ([ADR-007](ADR-007-hand-written-mermaid-for-the-system.md)).
- The pieces are values of the entry point, not ports of their own: the stages before the agent are not yet a list that one may extend from the settings, and the stages after the agent are the text stages run on each reply before it is cut into sentences, of one shape with those before the agent, then the synthesis and the effects of its channel.

## Alternatives considered

- **Regrouping the code by piece of the pipeline**: conversation touches every piece, control and recording cross it, and the output side will move with #253; the layout would follow a data flow that is still changing, while the abilities are stable (Q8).
- **Turn taking as a stage like the others**: its decisions depend on several signals at once, which a stage does not see; one pure function tested in one place keeps them (Q6).
- **A generic pipeline of interchangeable stages, assembled from the settings**: the stages are stable and what changes is the adapter behind each port, so the composability would cost a framework for no use today.
- **Attaching everything through the bus**: the bus carries the lifecycle and settings events only, and the audio path and turn taking stay on ports and their own stream (#242, Q4).
