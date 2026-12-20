# ADR-035 — The sound of the user's tools comes back through an output the bridge creates, and goes down under every voice

**Date**: 2026-11-29, amended 2026-12-20
**Status**: accepted; amended on 2026-12-06 (#242, #290, #324): the capture is an adapter in a package of its own, which owns the output and its recorder; amended on 2026-12-08 (#234): its layer is the programs' channel of the mix; amended on 2026-12-09 (#433): one output per entry, each recorder started when its entry is first heard; amended on 2026-12-20: a program the bridge launches for a tool is pointed at its output, the programs' channel goes down under every channel above it, the hold music below it goes down under it, and the curve is common to every channel in `[ducking]`

## Context

#120 asks for a music player driven by voice, with no integration proper to any player: the player plays to a virtual audio output that the bridge creates at start and removes at stop, on a machine with no prior setup, and the bridge takes its sound back into the call through the Linux audio system. While someone speaks, the speaker or the bridge, the music goes down and comes back once all is quiet, with levels and durations as settings.

ADR-030 mixes two layers, the voice and the music, in a pure domain, and stopping drops every layer. It says that changing how the layers meet, such as the music fading under the voice, changes that rule alone.

Checked on 2026-11-29 with PipeWire 1.0.5, on an output of test fed with a generated sine, the default output and input unchanged throughout:

- `pw-record` given `media.class` `Audio/Sink` as a property is an output of its own: other programs see it and play to it, and it writes what they play to its standard output as raw PCM. The output exists while the process runs and goes away with it.
- Given `stream.capture.sink` and `--target`, `pw-record` takes what an existing output plays instead.
- An output idle is suspended and writes nothing; a monitor of an existing output writes silence.
- The output declares the lowest `priority.session` and `priority.driver`, so it is never chosen as the default.

## Decision

- **An output of the bridge's own, from one process.** The sound of the tools comes through a port of its own, the tool sound, whose contract is the package `aican-tool-sound` and whose adapters are found by name through the entry point group `aican.tool_sounds`. Its PipeWire adapter, the package `aican-tool-sound-pipewire`, runs `pw-record` as a child process, as an output of the bridge's own with the lowest priorities, or takes the sound of an existing output the settings name. The adapter `none`, the package `aican-tool-sound-none`, leaves it out.
- **The adapter owns the lifetime of the outputs.** Each output lives exactly as long as its process, and no process outlives the adapter's async context manager: the port it gives, `heard(entry)`, starts the recorder of that entry and is an async generator of whole samples, PCM s16 mono at 48 kHz, which the core closes when it stops relaying; leaving the context ends every recorder. The bridge enters it through its factory, with its lifecycle published on the bus; a recorder that cannot start or stops by itself is a `Failed` problem that says why, and the core goes on without that entry. The `relay_tools` ability of the speaking feature keeps only what is the mix's: it plays what is heard, silence left out.
- **The recorder dies with the bridge.** It starts under `setpriv --pdeathsig SIGKILL` from util-linux, so the kernel ends it as soon as its parent ends, including when the bridge is killed outright, and the output goes with it. Measured on 2026-12-06 with PipeWire: after a `kill -9` of the process that held the adapter open, neither the output nor `pw-record` was left a second later.
- **An orphan's place is taken back.** Before it creates its outputs, the adapter looks in `/proc` for a recorder of the same user that holds an output of one of their names, and stops it, by `SIGTERM` then `SIGKILL` after a second: an element bearing the name of the bridge's own is an orphan that should not be there. A second bridge started in parallel takes the place of the first.
- **Settings.** `[tool_sound]` holds the keys every tool sound shares, which the contract fixes as a JSON Schema: `adapter` and `held`, which the mix applies. The keys of an adapter live in `[tool_sound.<adapter>]`, which only it reads and checks. The name of the output a launched program is pointed at comes from the adapter, through `output(section, entry)`, so that the core knows no output name.
- **Nothing proper to a player.** Any program that plays to that output is heard in the call; the bridge's own voice never passes through it, since it goes straight to the mix.
- **A channel of its own, live.** The programs' channel of the mix takes what the capture gives, below the clip and above the hold music. Unlike the bridge's voice and clips, it plays at once rather than after what is queued, nothing waits for it, and it holds a bounded amount of sound, so that the two clocks, PipeWire's and the transport's, never let it drift late.
- **Ducking in the pure domain.** The level of the programs' channel moves on every frame the transport pulls, from whether a channel above it sounds or the speaker's voice is detected; the entry point hands these moments from listening to the player. The hold music, below it, goes down under it the same way. The rules are scenarios of the mix's domain, and their levels and durations are the settings of `[ducking]`, common to every channel below the voice.
- **Stopping drops the bridge's sound in turn only**: speaking over the bridge cuts its voice and its clip, not the user's music nor the hold music.

## Consequences

- Nothing needs setting up on the machine, and nothing is left on it when the bridge ends, normally or killed. It needs `setpriv`, which util-linux ships.
- A program the bridge launches for a tool is pointed at the output of its channel through `PULSE_SINK`, which PulseAudio's client library reads and PipeWire's PulseAudio server honours; any other player has to be pointed at it by its own setting or by the user's, since the bridge does not move streams.
- At zero, the music of a tool declared on the programs' channel pauses over MPRIS and plays on once heard again (#433); a program not declared keeps playing unheard.
- The hold music goes down under the tools' sound as under a voice, and comes back up once it is quiet.
- Clock drift between PipeWire and the transport shows as a frame skipped now and then, or the oldest sound held dropped.
- The ramp is applied in pure Python to every frame of the tools' layer, on the event loop: a frame of 20 ms with the voice and the tools' sound costs about 0.19 ms, measured on the development machine, against 0.12 ms for the two layers of ADR-030.
- With loudspeakers in the room, the speaker's microphone may hear the music, and voice detection may then keep it down; the first slice assumes a headset or a close microphone, as #120 says.

## Alternatives considered

- **Ending the recorder from the bridge only**, as the first version did: when the bridge was killed, nothing ended the recorder, and an orphan kept the output of the previous session while a new one ran.
- **`pactl load-module module-null-sink`**, the PulseAudio way: a module of the server that outlives the bridge when it is killed, has to be unloaded by its index, and needs a second process to read its monitor.
- **`pw-cli create-node` with `support.null-audio-sink`**: the node belongs to the `pw-cli` process that created it, so a process must stay alive anyway, and one more process still has to read it.
- **The output's sound through the sound card**, played to the speakers and heard again by the microphone: the echo of #35, and no music for the listener on the other side of the call.
- **The tools' sound on the hold music's channel**: the hold music and the user's music would queue one after the other, and stopping would drop both.
- **Ducking decided in turn taking**, with `Duck` and `Unduck` commands: turn taking does not see the acknowledgements and announcements as voice, and the levels move with the frames played, which only the mix knows.
- **Stopping every layer**, as the mix first did: speaking over the bridge would also drop the user's music and the hold music, which only have to go down under the speaker.
