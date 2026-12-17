# ADR-045 — The bridge reloads its free settings on SIGHUP

**Date**: 2026-11-30, amended 2026-12-10 and 2026-12-17
**Status**: accepted; amended on 2026-12-06 (#242, #320): each section declares its own free keys, a reload is published as an event, and the keys every adapter of a step shares apply when they hold; amended on 2026-12-10 (#293): the echo filter is gone; amended on 2026-12-17 (#803): the file is read by the bridge and written by the person, but for `transport.adapter`, which a command writes on request

## Context

Issue #88 asks for settings to change without restarting the bridge, since a restart also ends the agent the bridge launched, and its work in progress. Until now every value was fixed when `converse` started: the settings were loaded once, the frozen `Ears`, `UtteranceRules`, mix and routes were built from them, and the conversation copied its settle, hold music delay and wait for an unanswered assistant into its state.

An inventory of the 100 settings on 2026-11-30, recorded in #88, sorted them by what a change costs: 25 free, read at each use or held in an immutable value that can be swapped while the state around it is kept; 20 that need a value or an adapter rebuilt between turns, such as the voice, which voices every clip again; 14 a model reloaded; 15 a reconnection; 26 a restart, among them the language, which the agent receives once in the instructions of the bridge's `voice` server. The maintainer chose to start with the free settings.

No systemd unit ran the bridge when this was decided: it was started from a terminal, through `uv run`, so `systemctl reload` did not apply, and `pkill -HUP -f aican-channel`, after its executable at the time, reached both `uv` and the Python process under it. A SIGHUP ended the bridge, its default action.

## Decision

- **SIGHUP asks for a reload**, the Unix convention for a service and what `systemctl reload` sends. The file is never watched: an editor saves in steps, and a typo would apply in the middle of a conversation. The bridge opens anyio's `open_signal_receiver(signal.SIGHUP)` around the session and hands each hangup to `reload_on`, which runs in the task group of the session.
- **The file is read, never written by the bridge.** The person writes it; the bridge reads it at start and at each reload, and writes nothing back, not even what a reload could not apply. The one exception is `transport.adapter`, which `aican transport use --permanent` writes on request, alone, keeping the rest of the file as it was.
- **Read and validated whole, in a thread.** `read_settings` reads `config.toml` and validates it, section by section, as at start, in a worker thread; an unreadable or missing file, a file that is not TOML, or a section refused come back as `Unreadable` with the reason, and the running settings stay. The reason leaves out the input values, so that a password typed in the wrong place never reaches the log.
- **Only the free settings apply, and each section names its own.** The model of each section, and of each sub-section of an adapter, declares the keys of its own settings a reload may apply; the root declares the steps and its own keys. `tuned()` walks them and names no key of an adapter: the running settings take the free keys of the new file, recursing into the sub-sections they name, and keep the rest. Adding an adapter never touches the reload. The log names what applied, and every other key that changed as needing a restart, comparing the running settings with the file's.
- **What applies must still hold.** The free keys of a section apply together when its model still validates with them; otherwise each applies alone when it holds, and the others wait for a restart, such as a `first_audio_timeout` above the running `timeout`.
- **An adapter change is a rebuild where the step can rebuild it, a restart elsewhere.** The acknowledgement, the source of the hold music, the voice detector, the end of turn, the speech recognizer and the input processing take the new adapter, the first three on any change to their section, adapter or table, the input processing on a change of its adapter or table. Every other step keeps its running adapter until it owns its lifecycle (#242), and takes only the free keys every adapter of the step shares, such as the settle, the silence or the tools' `held`, when the running adapter's settings still hold with them: no new value is mixed with the old adapter's unless its checks pass.
- **The environment wins.** A key set by a `AICAN_*` variable keeps the environment's value at every reload, as at start, laid over the file by the same function; when the file changes it, the log names the key and its variable, read case-insensitively and split on `__` as pydantic-settings does.
- **A reload is published.** Once the core has taken the new settings, a reload that applied keys publishes `Reloaded` with the keys it applied on the bus of the lifecycle and settings events (#242), and the configuration the bridge read, its path and the settings as taken, is where a subscriber reads its section. The parts of the core still get their values as below; an adapter in a package of its own subscribes.
- **Each consumer gets the new values its own way.** Turn taking receives a `Reconfigured` event carrying its free settings, applied in `step` and written first as Gherkin scenarios. Listening takes a `Tuning` on a memory stream of its own, one per consumer since anyio's streams give each item to a single receiver and have no broadcast, and applies the latest before each frame. The mix, the alignment of the input processing and the understanding are single objects already shared by several tasks on the one event loop, so they change in place: `Player.retune` through the domain's `retuned`, which keeps the level the tools' sound has reached; `Understanding.reroute`, which keeps the encoder and forgets the meaning it cached.
- **A PID file names the bridge.** The bridge writes its process id to a file of the user's runtime directory and holds an `flock` on it while it runs, as BSD's `pidfile(3)` does, so that a reader tells a running bridge from a file left by one that crashed without trusting an id the kernel may have reused. `aican settings reload` sends the SIGHUP to the holder.

## Consequences

- Tuning voice detection, the end of turn or the ducking no longer costs a restart of the session: edit, run `aican settings reload`, and the log says what applied.
- `speech_synthesis.cache_directory`, which was `cache_directory` at the root, applies with the rest of the speech settings: a new value builds a new speech adapter, which voices the clips into the new directory before the voice changes hands (#325).
- The `[logging]` section needs a restart in this step, so a reload never applies it and `dictConfig` cannot refuse it at reload.
- The traces' resource attributes, `silence` and `settle` among them, keep the values of the start until the telemetry is rebuilt.
- A SIGHUP no longer ends the bridge. It still ends with the session, on a goodbye, when the agent ends, or on a SIGTERM: the task group the reload runs in is cancelled, and the PID file removed.
- A SIGHUP that arrives before the receiver opens, while Python starts, still ends the bridge.
- A second bridge on the same machine finds the PID file taken and says so in its log; `aican settings reload` reaches the first one.
- The settings to rebuild between turns, the voice and the clips among them, come in a later step; the D-Bus interface of #124 may offer a `Reload` method doing what the signal does.

## Alternatives considered

- **Watching the file**, with inotify or a polling library: applies a half-written file or a typo mid-conversation, and makes every save a reload.
- **`pkill -HUP -f aican-bridge`**: reaches both `uv`, which forwards the signal, and Python, so the bridge reloads twice, and it matches any other process with that name.
- **A PID file without a lock**, checked with `kill(pid, 0)`: a file left by a crash names an id the kernel may have given to another process, which would then receive the SIGHUP.
- **One broadcast object for every consumer**, such as a shared "latest settings" cell: anyio has none, and reading a mutable cell from each task hides when a value changes; streams for the tasks that hold frozen values and in-place changes for the objects already shared keep each change at one point. Taken up again on 2026-12-06 for the adapters only (#242): an adapter the core does not know cannot be handed its values by the core, so it hears that keys changed on a typed broadcast and reads its own section, while the parts of the core keep their streams.
- **`tuned()` naming every free key, as first written**: each new adapter edited the reload, and the reload knew every adapter's settings.
- **Rebuilding the conversation with the new settings**: loses the turn in progress, where a domain event keeps its state.
- **Applying every key of a section whose adapter changed**: mixes two adapters' values that no validation checked together.
