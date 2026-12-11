# ADR-079 — A test that loads a real engine runs weekly and blocks no merge

**Date**: 2026-12-11
**Status**: accepted

## Context

Which test may load a real engine, which stage runs it and what each kind of test is called was decided file by file. Tests that download and run Whisper, Silero, Smart Turn or the encoder of the routes ran in the same suite as the tests of pure logic: a merge waited for hundreds of sentences scored by a real model, and a change of the code could be refused for the score of a sentence it did not touch, or for a download that failed. The CI also had to know these models, to cache them.

The maintainer settled the strategy on #353.

## Decision

Four kinds of tests, in two stages.

| Kind | What it exercises | Stage |
|---|---|---|
| Architecture | The structure, the import graph, the contracts and the entry points, read without importing them; never an engine | Fast |
| Unit | The logic, with fakes | Fast |
| Conformance | One adapter against the suite of its port, on a fake engine | Fast |
| Adapter integration | One adapter on its real engine: the same conformance suite, and what only that engine shows | Integration |

- **A real engine is what the repository neither locks nor starts**: a model to download, a service, a device. A library of `uv.lock`, or a daemon a test starts for itself from a declared system package, such as its own D-Bus or PipeWire, is fast, repeatable and alone, so it stays in the fast stage: a fake there would hold less.
- **The fast stage blocks a merge**: the `tests` and `packages` jobs of `Checks`. It downloads no model. `uv run pytest` runs it alone.
- **The integration stage blocks nothing**: the `integration` marker takes a test there. The `Integration` workflow runs it weekly and on demand, the packages each in its own environment, and downloads the models each time.
- **The 100 % branch coverage holds on the fast stage alone, with no exclusion.** The code that calls a real engine is therefore given it: the module of the engine takes the functions of its library in a frozen `Runtime`, and names the real ones once, in `start`; the adapter takes the function that loads its engine, the real one by default. A test hands both a fake.
- **A test never runs several real adapters at once.** The core's tests reach an adapter through the fakes `aican-testing` registers as `fake` under the entry points of the ports; those of the routes of a language pack, on the encoder the settings name, are integration tests.
- **What is registered imports without side effects** is a smoke check of the integration stage, as it runs each module in a process of its own.
- **No end-to-end test for now**: a trial of the whole bridge is done by hand.
- **Every stage runs with the variables the packages declare for their launch**, set by the `conftest.py` of the root before a test is collected, so that an engine is tried as the bridge runs it: ONNX Runtime sends no telemetry.

## Consequences

- A change of a model, of its revision or of the examples of a language pack may reach `main` with a sentence that no longer takes its route, and an adapter whose real engine no longer fits it. The weekly run tells, on `main`; whoever changes one of these runs `uv run pytest -m integration` first.
- An adapter that imports its engine too early, or writes, connects, starts or prints when imported, is found weekly.
- A fake holds only what its author knew of the engine: it does not find an update of a library that changes what the engine answers.
- The CI knows no model and caches none.

## Alternatives considered

- **Keep the real engines in the stage that blocks**: what was done; the most certain, at the price of downloads and of scores that refuse an unrelated change.
- **The integration stage at each pull request, not required**: the feedback comes earlier, but a red job nobody must fix is soon ignored, and it runs a model for changes that cannot affect one.
- **Every test that runs a real library or a daemon in the integration stage**: a smaller fast stage, but D-Bus, FFmpeg or PipeWire faked at each merge, where [the real thing is fast and repeatable](https://abseil.io/resources/swe-book/html/ch13.html), would hold less than today.
- **Excluding the modules of the engines from the coverage**: fewer lines, but the code that calls an engine would be checked by nothing that blocks.
- **Replacing the library with a mock**: the tests mock no type they do not own; the `Runtime` names only the calls the adapter makes.

Sources: [Contract tests](https://martinfowler.com/bliki/ContractTest.html), Martin Fowler; [Test sizes](https://testing.googleblog.com/2010/12/test-sizes.html), Google; *Growing Object-Oriented Software, Guided by Tests*, Steve Freeman and Nat Pryce.
