# ADR-063 — Each port has a contract package, and adapters are packages found through their entry points

**Date**: 2026-12-06
**Status**: accepted

## Context

[ADR-027](ADR-027-every-brick-of-the-voice-chain-is-swappable-behind-a-port.md) put every brick behind a port, but the composition root still starts, retunes and stops particular adapters itself, and one pydantic model holds the settings of every adapter. #242 sets the target: the bridge knows its pipeline and its ports, each adapter owns its lifecycle and its own part of the settings, and the bridge only knows the name written in the file. Its decisions of 2026-12-03 and 2026-12-05 settle the shape: a small shared kernel holding the lifecycle and settings events, an in-house typed bus on anyio memory streams, each adapter validating and documenting its own section, and adapters discovered through package entry points, which makes the contract a public interface to version.

#262 settled the form of the transport port on 2026-12-06. #318 settled, the same day, how the packages of a workspace may depend on each other, how their versions move, and where the settings shared by every transport live. This decision records those answers and the first packages that apply them; no adapter has moved yet.

## Decision

### Packages and their graph (#318)

1. **Grain.** One package per adapter, all in this repository, in a uv workspace.
2. **Contracts.** One contract package per port, plus one small shared kernel package, rather than one contract for every port. Their versions are independent.
3. **Fakes and conformance suites** live in a testing package of their own; no contract depends on pytest.
4. **What a contract imports:** the standard library and anyio only. The schema of a settings section is a JSON Schema, which is the reference; our own adapters validate their section with pydantic in strict mode, and the contracts stay free of pydantic.
5. **Allowed graph.** An adapter depends on its contract and its own third-party packages. The core depends on the contracts. The core never imports an adapter: it loads one through its entry point at run time. An adapter never imports the core or another adapter.
6. **Shared code.** Code used by one adapter lives in it; code used by the core only lives in the core; code used by at least two packages becomes a small package of its own, `aican-<name>` with its module `aican_<name>`, which imports no other member and may be depended on by the core and by every adapter, never by a contract, the kernel or the testing package. The first is `aican-audio`, the PCM and WAV computations that the core, the recording buffer, the Mumble transport and the speech synthesis adapter share; it declares numpy and soxr, which it alone imports for them.
7. **Versions.** Semantic versioning for every package, each with its own version, in 0.1.x as long as nothing is published.
8. **Bounds between members.** A compatible range, `>=x.y,<x+1`, with the workspace link in development; CI also tests against the lowest supported contract version, with the `lowest-direct` resolution.
9. **Public surface.** Public means the names without a leading underscore. `griffe check` compares each contract with its last tag, to catch a breaking change before it is released. Griffe is the de facto tool, not a standard; its maintenance was checked on 2026-12-06: version 2.4.1 of 2026-10-22, six releases since August 2026, the last commit on 2026-11-28, ISC licence, about 27 million downloads a month according to pypistats, 58 contributors, but one maintainer wrote nearly all of it, who is funded by sponsors. That one maintainer is the risk to watch.
10. **Environment per package.** A CI matrix runs `uv sync --package X --exact`, then the tests and deptry of that package alone, so a package that only works thanks to a neighbour's dependency fails.
11. **Incompatible environments.** The Voxtral client is a member of the workspace; the vLLM server stays a locked project of its own, outside the workspace, since its dependencies do not fit the bridge's.
12. **Extras.** The current extras stay, as shortcuts to adapter packages, to reassess with use.
13. **Default install.** It includes Voxtral, the only speech synthesis adapter today; to revisit, towards a light default, once there are alternatives.
14. **Names and layout, Python's standard ones.** A package is `aican-<port>-<adapter>`, its module `aican_<port>_<adapter>`, in `packages/<package>/src` with its tests in `packages/<package>/tests`; its entry points are in the group `aican.<port>s`. No namespace package. The kernel is `aican-kernel`, the contract of a port `aican-<port>`, the testing package `aican-testing`, and a shared package named after what it holds, as decision 6 says.
15. **Development tools** are in one `dev` group, at the root.
16. **Transitive imports are forbidden:** every package declares what it imports (deptry's DEP003).
17. **Licences.** Every package declares its licence, MIT for ours, and ships its text, linked from the root's `LICENSE`. pip-licenses checks an allow-list in CI (#316); Apache-2.0 is flagged and accepted case by case.
18. **Publication.** Everything stays in this repository until the release on PyPI (#17); a publication strategy of its own (core, contracts, adapters the user picks, a light default) is to be thought again then.
19. **`requires-python`** has the same floor for every package, Python 3.14, except the vLLM server.

The owner's direction: in the end, the user picks their adapters, with a default that works everywhere.

### The kernel

- **An adapter's lifecycle is its async context manager.** The kernel's `Adapter[P]` protocol is what every adapter of every port offers: `schema`, the JSON Schema of its own section, with a `description` on every field; `available()`, whether it can run on this system; `problems(section)`, every problem of its section at once; and `opened(section, context)`, an async context manager that prepares on entry, gives the port `P`, and stops on exit.
- **A section is a `Mapping`** of the adapter's table, handed as it is; the bridge does not read it.
- **A problem** carries a category, one of could not start, stopped while running, in trouble but recovering, and fatal, on which the bridge decides; a readable message; and a technical detail. The bridge passes the message and the detail on without interpreting them.
- **The context** is what the bridge hands an adapter: the name of its brick, the bridge's clock, and the publisher of the bus. It stays minimal and frozen, as everything the bridge hands to adapters.
- **Five events** make the bus: `Starting`, `Ready`, `Failed` with its problem, and `Stopped`, each naming its brick, and `Reloaded`, carrying the keys that changed. A transport's own lifecycle facts are said with them: a lost connection or device is `Failed` with a problem in trouble but recovering, its return is `Ready`.
- **The bus** is a typed broadcast on anyio memory streams: a subscriber gets a stream of the events of one class, every subscriber of that class gets each one, and a publisher waits for a subscriber whose buffer is full, so nothing is lost and order holds; a subscriber that leaves no longer holds a publisher.
- **Discovery.** The entry point of an adapter names a callable that takes no argument and builds the adapter, usually its class. Finding a name gives the adapter, an `Unknown` with the names registered, or an `Unfit` when what is registered does not build the port; the core reports the last two as problems of the section. Installing a package runs no code and writes nothing to the configuration.

### The transport contract (#262)

- **Protocols.** `TransportAdapter` is the kernel's `Adapter` of a `Transport`. A `Transport` has its `capabilities`, `carry(outgoing)`, and `discard()`. `carry` is an async generator, closed by the core when it stops carrying, and the only phase in which audio is pulled and received; opening pulls nothing. `discard()` drops what was pulled and not yet played.
- **Audio.** Always PCM s16, mono, at 48 kHz, in both directions, in frames of a whole multiple of 10 ms, as [ADR-030](ADR-030-the-transport-pulls-what-it-sends-from-one-player.md) says. The transport pulls through `Outgoing(size, due)`.
- **What arrives** is the `Received` union: a `Frame` with its PCM, `at`, the estimated capture time of its first sample on the bridge's clock, `position`, counted in samples so that a gap or a drift shows, and its `Speaker`, whose identifier is stable for the session; the end of a transmission; a person speaking; a speaker joining or leaving; a stall; an `Overrun`, when the adapter's bounded queue dropped its oldest frames, with the number of samples dropped; and an `Underrun`. The input reaches the core through that bounded queue, held by the adapter; a device callback never blocks its real-time thread and hands over through `call_soon_threadsafe`.
- **Capabilities** are four booleans the core decides on, `cancels_echo`, `exact_timing`, `several_speakers` and `overlaps`, each `False` unless the adapter declares it. A new capability comes with that cautious default, and the core then does the work itself.
- **Stability.** What the bridge hands to adapters stays minimal and frozen; what adapters produce, `Received` and `Capabilities`, may grow, and only the core matches on it, with `assert_never`.
- **Settings (point a of #318).** The keys shared by every transport live in `[transport]` and belong to the contract, as a JSON Schema: `adapter`, the name registered in `aican.transports`, whose change rebuilds the transport between two turns; `listened`, the people the bridge listens to; and `distrusted`, the capabilities the bridge does not trust. The bridge reads them and applies them itself, so no adapter reads `[transport]`. The keys of one adapter live in `[transport.<adapter>]`, opaque to the bridge. The bound of the input queue is not shared: it belongs to each adapter, whose library sets how it buffers.
- **Conformance.** `aican-testing` publishes a pytest suite, `TransportConformance`, that every transport adapter runs by subclassing it and giving two fixtures, `transport_adapter` and `transport_section`. It checks that every setting is described, that the section given raises no problem, that opening pulls nothing, that frames and pulls last whole multiples of 10 ms, that positions count samples, that capture times never go back, that every frame names its speaker, and that the sound still comes after a discard. The suite is a public interface, versioned with its package.
- **The fake loopback transport** in `aican-testing`, registered as `loopback` in `aican.transports`, sends what it pulls back as input after a settable delay and with a settable gain. Its clock is deterministic: its times are counted from its samples, from one reading of the bridge's clock. It passes the conformance suite, and lets the core be tried with no device.

### The Mumble transport (#323)

- **Package.** `aican-transport-mumble`, registered as `mumble` in `aican.transports`; it validates its table with pydantic in strict mode, except the port and the path of the server certificate, which an environment variable gives as text, and it never reads `[transport]`.
- **Lifecycle.** Opening it starts the connection, which stays up and is retried with a growing wait; it does not wait for the first connection, so the bridge starts with the server down. Each connection publishes `Ready` and its end publishes `Failed` as a problem in trouble but recovering, as the kernel says. The connection pulls the player only while `carry` runs, and what arrives while nothing carries is dropped.
- **What it says.** It declares `several_speakers`, since each person has a stream of their own, and not `overlaps`, since the server drops a second session of the same certificate. A speaker is identified by the hash of their certificate, or by their session when they have none; the frames of every user reach the bridge, which keeps those of the people in `listened`. Its input queue holds 256 frames and drops the oldest with an `Overrun`; `discard()` does nothing, as #262 decided.
- **Time.** `at` is the time the frame arrived on the bridge's clock and `due` the time of the pull, both approximate, so it declares no exact timing and the bridge follows the echo's delay itself. `position` counts the samples received, with those of the frames the server numbers as skipped.

### The speech synthesis (#325)

- **Packages.** `aican-speech` is the contract of the port, `aican_speech`, with its adapters in the group `aican.speeches`; `aican-speech-openai` is the adapter for servers with the OpenAI speech API, such as Voxtral on vLLM, registered as `openai`. The test of the architecture reads a group's plural with an `es` after a word ending in `ch`.
- **The port.** `Synthesis` gives a `fingerprint`, which names what makes the clips of one voice differ from another's; `attributes`, text the telemetry records about the voice; `whole(sentence)`, the PCM of a sentence or a `SynthesisFailed`; `stream(sentence, hear)`, which hands the PCM on as it arrives; and `cache(name)`, a `Cache` of the clips of that name, kept on disk under the fingerprint: voicing one when it is missing, `stored` for reading only, and `prune`. The voice is PCM s16, mono, at 48 kHz, as everywhere in the bridge.
- **What the adapter owns.** Its connection, its health, its FFmpeg post-processing and its clip cache. The post-processing and the cache leave the core with it, since they exist for this adapter only.
- **Settings.** `[speech_synthesis]` keeps the keys every adapter shares, in the contract's schema: `adapter`, `gain`, and `cache_directory`, which was at the root of the file and is refused there with a message that says where it went. The table of the adapter, `[speech_synthesis.openai]`, is the adapter's alone and keeps its keys. The bridge hands the adapter that table with the shared keys, the voice of the language, which the adapter uses when its own settings name none, and the `[post_processing]` section it still reads (ADR-039): a provisional coupling, since `[post_processing]` and `gain` belong to the mixing console of #253.
- **Health.** The adapter publishes `Ready` once the server's health route answers at start, `Failed` as a problem in trouble but recovering while it does not, and the same two after a request that fails and the next that succeeds, each said once. It runs no probe after start. The bridge reads that on the bus, and keeps the last state it heard, for the greeting, for what it takes while the voice is not ready and for the `reply` tool: the channel's entry point opens no connection to the speech server any more (ADR-060).
- **Reload.** A change of the section opens a new instance of the adapter beside the running one, which the generic switch holds as a standby; it takes over once its clips are voiced, never before, and the old instance then leaves its context (ADR-047). The core reloads the adapter's table as a whole, and a change of the adapter itself still needs a restart.
- **Conformance.** `aican-testing` publishes `SpeechConformance`: every setting is described, the section given raises no problem, the adapter says that it starts and that it stops, and its voice and its cache have the shape of the port.
- **In the core**, the `speak` ability is gone: cutting a reply into sentences went to the domain of the speaking feature, and the functions that voice a sentence through a `Synthesis` and log a failure to the entry point of the speech, since a shell imports no package outside the core (ADR-041).

## Consequences

- The kernel and the transport contract import only the standard library, anyio and, for the contract, the kernel; a test on the import graph fails otherwise.
- The core opens its transport through the entry point named in `[transport]`, with the lifecycle events of its brick on the bus; the Mumble transport, `aican-transport-mumble`, is the first adapter in a package of its own, and the speech synthesis, `aican-speech-openai`, is another. The root project lists `aican-testing`, the Mumble transport and the speech synthesis in its `dev` group only, so the package published today does not depend on workspace members that are not on PyPI, and the default install has neither a transport nor a voice until they are installed beside it.
- The core reads `[transport]` once, at start: a change of the section, the adapter included, is named as needing a restart, since the core does not yet rebuild a transport between two turns.
- The core refuses a table named after an adapter that is not the one chosen, as it does for the other sections, and shows the problems of the chosen adapter under `[transport]`, each with the name of its table.
- The root's tests, type checks and coverage take in `packages/`. The checks per package, the graph between packages, Griffe, the licences and the environment per package are those of [ADR-041](ADR-041-only-the-adapters-that-declare-a-tool-import-it.md).
- Every package carries the empty `py.typed` marker of [PEP 561](https://peps.python.org/pep-0561/), so that a contract is typed for its users; it is the one empty file, other than an `__init__.py`, that the rule refusing empty files lets through.

## Alternatives considered

- **One contract package for every port:** one version for unrelated ports, so a change to one port would be a new version of all.
- **Contracts on pydantic:** the schema would be pydantic's, and every adapter, including one written by someone else, would have to follow pydantic's versions.
- **Fakes and the conformance suite inside each contract:** every contract would depend on pytest.
- **`pyee` for the bus:** its events are untyped strings and its emitter runs on asyncio, outside the anyio task groups (#242, question 3).
- **The bound of the input queue in `[transport]`:** every adapter would read the shared section as well as its own, and the right bound depends on how each library buffers.
- **`carry` typed as any async iterator, as first sketched:** the core could not close it when it stops carrying, so an adapter's background work would outlive the carry.
- **A namespace package `aican.<port>`:** set aside by decision 14, for distinct top-level modules named after their packages.
