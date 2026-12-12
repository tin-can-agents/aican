# ADR-079 — A test that loads a real engine runs in a job of its own and blocks a merge

**Date**: 2026-12-11, revised 2026-12-12
**Status**: accepted

## Context

Which test may load a real engine, which stage runs it and what each kind of test is called was decided file by file. Tests that download and run Whisper, Silero, Smart Turn or the encoder of the routes ran in the same suite as the tests of pure logic: a merge waited for hundreds of sentences scored by a real model, and a change of the code could be refused for the score of a sentence it did not touch, or for a download that failed. The CI also had to know these models, to cache them.

The maintainer settled the strategy on #353: the tests of a real engine left the `tests` job for a stage of their own, which the `Integration` workflow ran weekly and on demand, and which blocked no merge.

On 2026-12-12 the maintainer reversed the last part (#681): a check that blocks nothing, and that nobody must look at, is not looked at. His count of the month before the split found that these tests had almost never refused a merge: one score of Smart Turn, flaky on one day and fixed, and no failed download nor network error. What made a merge wait was that they ran in the `tests` job, in series with the fast stage. On the two runs of `Integration` on 2026-12-11, each downloading every model, its job `core` took 80 and 113 s and its job `packages` 37 and 42 s; the `tests` job of `Checks` took 96 s on `main` the next night.

## Decision

Four kinds of tests, in two stages.

| Kind | What it exercises | Stage |
|---|---|---|
| Architecture | The structure, the import graph, the contracts and the entry points, read without importing them; never an engine | Fast |
| Unit | The logic, with fakes | Fast |
| Conformance | One adapter against the suite of its port, on a fake engine | Fast |
| Adapter integration | One adapter on its real engine: the same conformance suite, and what only that engine shows | Integration |

- **A real engine is what the repository neither locks nor starts**: a model to download, a service, a device. A library of `uv.lock`, or a daemon a test starts for itself from a declared system package, such as its own D-Bus or PipeWire, is fast, repeatable and alone, so it stays in the fast stage: a fake there would hold less.
- **The fast stage** is the `tests` and `packages` jobs of `Checks`. It downloads no model. `uv run pytest` runs it alone.
- **The integration stage blocks a merge too, from jobs of its own**: the `integration` marker takes a test there. The jobs `integration-tests`, for the core, and `integration-packages`, each package in its own environment, run in `Checks` beside the fast stage, on every pull request, in the merge queue and on `main`, so that a run lasts as long as its slowest job rather than the sum of both stages. `checks` waits for them as for every other job, so the ruleset keeps requiring `checks` and `secrets` alone.
- **The models are cached for a week**: each job restores `~/.cache/huggingface/hub` and `~/.cache/pooch` under a key named after the job, the ISO week and the hash of the settings and the adapter tests of the packages, where the models and their revisions are pinned, and saves them from `main` only, as setup-uv saves its cache. The first run of `main` in a week downloads every model again from its host, so a model its host no longer serves is found within a week.
- **No workflow of its own**: the weekly `Integration` workflow is removed, since the checks of a merge run the same jobs and download the models at least weekly.
- **The 100 % branch coverage holds on the fast stage alone, with no exclusion.** The code that calls a real engine is therefore given it: the module of the engine takes the functions of its library in a frozen `Runtime`, and names the real ones once, in `start`; the adapter takes the function that loads its engine, the real one by default. A test hands both a fake.
- **A test never runs several real adapters at once.** The core's tests reach an adapter through the fakes `aican-testing` registers as `fake` under the entry points of the ports; those of the routes of a language pack, on the encoder the settings name, are integration tests.
- **What is registered imports without side effects** is a smoke check of the integration stage, as it runs each module in a process of its own.
- **No end-to-end test for now**: a trial of the whole bridge is done by hand.
- **Every stage runs with the variables the packages declare for their launch**, set by the `conftest.py` of the root before a test is collected, so that an engine is tried as the bridge runs it: ONNX Runtime sends no telemetry.

## Consequences

- A change of a model, of its revision or of the examples of a language pack, or an update of an engine's library, is tried on the real engine before it reaches `main`; so is an adapter that imports its engine too early, or writes, connects, starts or prints when imported.
- A flaky score of a real model, or a failed download, can refuse an unrelated change again; it is fixed, not retried until green nor moved out of the stage.
- A run of `Checks` grows by nothing while the integration jobs end before the `tests` job; a run that downloads the models, after a change of a file of the key, may outlast it by a few tens of seconds.
- A model pinned outside the files of the key is downloaded at each run until one of them changes.
- A pull request run early in a week, before `main` saved that week's cache, downloads the models; so does a pull request that changes a file of the key, at each run.
- The runners spend two more jobs per run; the repository is public, so they cost nothing.
- A fake holds only what its author knew of the engine; the real one, at each pull request, finds what the fake misses.
- A model removed from its host is found by the first run of a week, which may be a pull request it has nothing to do with.

## Alternatives considered

- **Keep the real engines in the `tests` job**: what was done before #353; as certain, but a merge waited for both stages in series.
- **The integration stage weekly only, blocking nothing**: what #353 chose; a red run on `main` that no merge waits for was not looked at.
- **The integration stage at each pull request, not required**: the feedback comes earlier, but a red job nobody must fix is soon ignored.
- **Running it only when a change touches a package with an engine**: fewer runs, but a filter by paths misses the changes that reach an engine through `uv.lock` or a shared package, and a skipped job would have to be let through `checks`.
- **Keeping the `Integration` workflow and calling it from `Checks`**: one definition for the checks of a merge and a weekly run without cache, but zizmor's `self-repository` audit asks for GitHub's `uses: $/…` syntax, which actionlint 1.7.12 rejects (rhysd/actionlint#711), as ADR-026 found for a composite action; copying its jobs into both files would have to keep them in step by hand.
- **A cache kept until the pins change**: fewer downloads, but no run would download a model again while its pins stay, so a model its host removed would go unnoticed until then.
- **A cache restored from any older key**: a changed revision would download only its own model, but each saved cache would keep every revision before it.
- **Every test that runs a real library or a daemon in the integration stage**: a smaller fast stage, but D-Bus, FFmpeg or PipeWire faked at each merge, where [the real thing is fast and repeatable](https://abseil.io/resources/swe-book/html/ch13.html), would hold less than today.
- **Excluding the modules of the engines from the coverage**: fewer lines, but the code that calls an engine would be checked by nothing in the fast stage.
- **Replacing the library with a mock**: the tests mock no type they do not own; the `Runtime` names only the calls the adapter makes.

Sources: [Contract tests](https://martinfowler.com/bliki/ContractTest.html), Martin Fowler; [Test sizes](https://testing.googleblog.com/2010/12/test-sizes.html), Google; *Growing Object-Oriented Software, Guided by Tests*, Steve Freeman and Nat Pryce.
