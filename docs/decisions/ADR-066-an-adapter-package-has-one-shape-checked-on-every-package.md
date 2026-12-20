# ADR-066 — An adapter package has one shape, checked on every package

**Date**: 2026-12-08, revised 2026-12-11, amended 2026-12-20
**Status**: accepted; amended on 2026-12-10 (#354): a domain no longer imports the audio functions of `aican-audio`; amended on 2026-12-11 (#399): outside `adapter.py`, a class may declare the port it satisfies by inheriting from its protocol, two absent ports share nothing, and a shared package keeps its pure decisions in a domain too, and one with none says why, and every adapter has the shape, the list of those not yet migrated gone; amended on 2026-12-12 (#387): the domain of a member that is not an adapter has its imports checked too; corrected on 2026-12-12 (#399): alint names no package as an exception and the ACP assistant runs the common conformance, as every adapter does; amended on 2026-12-13 (#399): the kernel is named among the shared packages with no domain; amended on 2026-12-20: the drain delay is named by its setting, without its value

## Context

[ADR-063](ADR-063-each-port-has-a-contract-package-and-adapters-are-packages-found-through-their-entry-points.md) made each adapter a package of the workspace, and [ADR-041](ADR-041-only-the-adapters-that-declare-a-tool-import-it.md) and [ADR-043](ADR-043-the-domain-is-pure-and-tools-hold-it.md) set the rules of the core: what a domain, a shell and an adapter import, and what a domain may do. Seen at f6ebe6c, those rules stopped at the packages: their modules mixed decisions, settings and tools in flat files, the settings of the OpenAI speech adapter imported its process launcher, its HTTP client imported its cache and its effects, and the adapter itself published `Starting` and `Stopped`.

On 2026-12-07 the maintainer decided that every rule of the bridge holds for the implementations (#387): each package has a pure domain under the same checks and mutation testing, one shape, and layers locked by automated checks. #397 writes those checks and applies them first to two pilots, `aican-speech-openai`, the richest adapter, and `aican-echo-filter-none`, one with no logic of its own, before #399 moves the others one at a time.

## Decision

**The shape of an adapter's module.** It holds `adapter.py` and `settings.py`, and may hold `domain/`, `implementation/`, `commands/` and `resources/`, nothing else; a folder with nothing in it is removed, so a package with no decision of its own has no `domain/`.

- `adapter.py` is the only composition root. It validates the section, builds each technique and plugs them into one another, and decides nothing: a rule found there goes to the domain. Every adapter class is a frozen dataclass that does not inherit from its port's protocol.
- Outside `adapter.py`, a class may inherit from the protocol of its port, only to declare that it satisfies it. Composition is preferred over inheritance everywhere: no class inherits code from another.
- `settings.py` never imports the implementation. Each level receives its own part of the configuration: a technique gets values, never the settings model.
- `domain/` holds Python only, no folder, and follows [ADR-043](ADR-043-the-domain-is-pure-and-tools-hold-it.md): its ast-grep rules and Ruff's `banned-api` cover `packages/*/src/*/domain/**` and the tests in `packages/*/tests/domain/**`, and it has its property tests.
- `implementation/` holds one folder per technique, each holding Python only, with simple file names: `http`, `ffmpeg`, `disk`, `process`, `bus` for the speech adapter. A technique never imports another: when one needs another, it declares a protocol and `adapter.py` plugs them together, as the HTTP technique of the speech adapter declares `Effect`, `PostProcessing`, `Voice`, `Clips` and `Readiness`.
- A heavy engine, one the adapter loading test refuses at import, lives in `implementation/<technique>/engine.py`, the only module that imports it, loaded through the kernel's `deferred`.
- `resources/` holds the data the package ships, never code, read through `importlib.resources`, so that an installed wheel finds it; no module of a package reads `__file__`. The Voxtral server script and its locked project are the first ([ADR-062](ADR-062-voxtral-starts-offline-from-a-locked-environment-and-its-unit-fails-when-it-dies.md)).

**Layers.** An import-linter `layers` contract, exhaustive, holds every package of the shape as a container: `adapter | commands`, then `settings`, then `implementation`, then `domain`, each importing only what lies below. An `independence` contract keeps the techniques apart, those of a package and those of two, which one wildcard names, `*.implementation.*`. A pytest check on grimp's graph holds the base of each layer: a domain imports the reviewed standard library of ADR-043 and the values of its own contract, and reaches no outside package even through another module, as [ADR-041](ADR-041-only-the-adapters-that-declare-a-tool-import-it.md) holds, so not the audio functions of `aican-audio`, which compute with numpy; the settings the standard library, pydantic, the settings of their contract and their domain; a technique the standard library, the tools outside the workspace, its own technique, its domain, its contract, the kernel and the shared packages. Every other import is a named exception, one pair per line, which fails once unused; there is none.

**Who says a brick starts and stops.** The core alone publishes `Starting` and `Stopped`, around the opening of each brick, without knowing anything of the implementation; an adapter publishes only `Ready` and `Failed`, and an ast-grep rule refuses `Starting(` and `Stopped(` in every package but the kernel and `aican-testing`. The speech synthesis says itself when its voice answers, so the core opens it with a variant that publishes `Starting` and `Stopped` and leaves `Ready` to the adapter.

**A conformance common to every adapter.** `AdapterConformance`, in `aican_testing.conformance`, is run by every adapter beside the suite of its port: it publishes neither `Starting` nor `Stopped`; it says `Ready` only once per return from a failure; two openings at once share nothing, two absent ports, `None` and `None`, being nothing to share; leaving ends within the drain delay of the bridge, `drain_after` of its settings ([ADR-047](ADR-047-a-reload-rebuilds-the-voice-the-music-and-the-files-between-turns.md)), and leaves no task behind.

**Tests mirror the source**, subfolders included: `tests/domain/`, `tests/implementation/<technique>/`, `tests/commands/`; the data they read is in `tests/fixtures/`. A test imports only what its unit may import, plus pytest, Hypothesis and `aican-testing`.

**Mutation testing covers every domain.** mutmut names a module after its path below `src`, and puts only the root's `src` on the path, so each package with a domain carries its own `[tool.mutmut]`, which a test requires, and `scripts/mutation.sh` runs it in the package's folder after the core's, in the weekly workflow.

**The shared packages follow the same rules.** A shared package keeps the decisions it computes on plain values in a `domain/`, under the same checks, its domain importing only the reviewed standard library of ADR-043 and itself since it has no contract, property tests and mutation testing as an adapter's, its tools in the modules beside it. One with no such decision has no domain, for a reason written here:

- `aican-kernel`: it takes no decision, as [ADR-063](ADR-063-each-port-has-a-contract-package-and-adapters-are-packages-found-through-their-entry-points.md) records; its events, problems, commands, launches and context are frozen values, its discovery reads the installed entry points, and its bus is a class holding a mutable list of deliveries, which `subscribed` removes in a `finally`: neither mechanism could live in a pure domain.
- `aican-rotation`: when to rotate and which copies to keep are the standard library's `TimedRotatingFileHandler`; what it adds, a fixed `.gz` suffix and the gzip copy of a file, is a constant and a file operation.
- `aican-testing`: its fakes, samples and conformance suites are the oracles of the tests of the core and of every adapter, which run them; they decide nothing for the bridge, and mutating them would test the tests.

**Scope from the workspace.** Every check takes its packages from the members of the workspace, not from a hand-written list, and holds every adapter: #399 migrated them one package at a time, each leaving a list of the adapters not yet migrated, which went with the last one. The alint rules apply to every package and name none as an exception; a test fails once an exception names a path that no longer exists.

## Consequences

- The speech adapter's decisions, the address of a local server, the compression, the pace, the readiness, the names of the clips and the cutting of samples, are pure functions with their property tests and their mutants; its HTTP technique is tested with fakes of the protocols it declares.
- A new adapter package must take the shape to pass: a file beside `adapter.py` and `settings.py`, a technique importing another, a domain reading the settings or a test reaching past its unit fails a check.
- The conformance's bound on leaving is the default drain delay, which a test of the core keeps equal to the setting.
- Each package with a domain carries a `[tool.mutmut]` table in its `pyproject.toml`, beside its project.

## Alternatives considered

- **Migrating every package at once.** The checks would land with thirty packages moving under them; two pilots, one rich and one empty, show the shape before the rest follows.
- **A hand-written list of the packages in scope.** It falls behind silently when a package is added; the roles of the workspace already tell an adapter from a contract.
- **Shape rules in alint only.** alint cannot tell an adapter from a contract by its path, `aican-tool-sound` and `aican-tool-sound-none` having the same form, and cannot fail on an exception that is no longer needed: the rules on adapters are a pytest check on the members of the workspace.
- **One mutmut run for the whole workspace.** mutmut derives a module's name from its path after `src.`, so a package's module would be named after its folder and no test would reach its mutants.
- **Adapters still publishing `Starting` and `Stopped`.** Each adapter would repeat what the core already knows from opening it, and could forget it.
