# ADR-017 — The test suite and the environments of the packages run in CI, not on commit or push

**Date**: 2026-11-13, revised 2026-12-09
**Status**: accepted

## Context

Every prek hook ran at each commit and again at each push, pytest included. On 2026-11-13, `uv run prek run --all-files --verbose` timed the whole suite with branch coverage at 51 s, while every other hook took under 4 s: basedpyright 3.6 s, validate-pyproject 2.9 s, the import-linter contracts 0.3 s, gitleaks 0.3 s, the rest 0.1 s or less. The suite then moved to the push.

Work goes test first, one small commit per behaviour, so a minute of waiting at each commit makes commits fewer and larger, and history harder to read. The tests concerned by a change already ran while writing it. Each commit of a pull request is meant to read well on its own.

By 2026-12-09 the push had become the wait. The workspace held 55 members, and a hook had been added for `scripts/package-environments.sh`, which syncs each member alone and runs its deptry, its tests and the licences, at the push of any change under `packages/`. On 2026-12-09, `uv run prek run --hook-stage pre-push --verbose --files packages/aican-audio/src/aican_audio/pcm.py`, a change of one source file of one package, on the maintainer's 24-core machine loaded by other work, took 258.8 s: pytest 160.9 s for 5653 tests, the environments of the packages 81.7 s, basedpyright 12.3 s, uv audit 1.4 s, every other hook 0.4 s or less. A push of one test file of the core paid the same suite. The maintainer asked for a push of a few seconds, a minute at most: either run only what the pushed change concerns, or leave the rest to the CI, which runs it anyway.

The environments of the packages also failed a push for a reason of the machine rather than of the change: a stale entry of uv's cache gave a member's isolated environment an old build of `aican-testing`, until a `pyproject.toml` was touched to invalidate it. The script now installs `aican-testing` editable, which fixes the CI as well, since it runs the same script; the failure was a defect of the script, not a reason of its own to leave the push.

The same day the suite was run again and again across pytest-xdist workers, in a random order given by pytest-randomly, with 24 then 4 workers, on that loaded machine. Three tests failed only under load, and one branch was covered only by chance; each was fixed rather than excluded: the activity listener's tests spoke before the socket listened, the PipeWire test stopped a daemon already reaped, the sheet tests gave their MCP server less patience than the MCP source's own tests, and the PipeWire pump woke with no cycle queued only when a stop happened to land between two cycles, which a test now brings about on purpose.

## Decision

- **No test runs at commit or push.** The `pytest` and `package-environments` hooks are removed from the prek configuration. The CI runs them on every pull request, in the merge queue and on `main`: the `tests` job runs the whole suite with 100 % branch coverage, the `packages` job runs `scripts/package-environments.sh` as a matrix over `workspace` and every member, licences included.
- **A push runs the commit checks again**, on the files it pushes, and `uv audit`, which stays at push only; commitizen stays at the commit message.
- **Between commits and before a push**, developers and agents run the tests concerned, with `uv run pytest <paths> --no-cov`, and, for a package whose dependencies, layout or tests changed, `scripts/package-environments.sh packages/<member>/`.
- `uv run prek run --all-files --hook-stage pre-push` runs every hook of a push; `uv run pytest -n 4` runs the whole suite with its coverage across four pytest-xdist workers, as the CI does, and `scripts/package-environments.sh` every environment.
- **A test shares nothing with another**: no fixed file, port, socket, process or name outside its own `tmp_path`, and no order; it waits on a sign that what it needs is ready, never on time. A test that fails only in parallel is fixed, never excluded from the workers.

## Consequences

- A commit takes a few seconds, and a push about as long: on the same change and the same loaded machine, 16.0 s at the median of three runs, basedpyright 11.8 to 14.0 s of it, and 13.0 s for a change of one test file, `packages/aican-audio/tests/test_pcm.py`, which ran before the same hooks as a change of source, the whole suite and every environment included.
- A pushed branch may fail its tests, its coverage or a member's environment; the CI reports it on the pull request, and the merge queue keeps it from `main`. A failure shows minutes after the push, on a public branch, rather than before it.
- A commit in the middle of history can fail its tests, as before. The tests concerned, run between commits, make it rare.
- The coverage threshold is checked by the CI only: a run of the tests concerned measures no coverage.
- `git push --no-verify` is no longer the way to skip a slow suite, since a push no longer runs one.

## Alternatives considered

- **Keep the suite at commit**: every commit is known green, but costs a minute, which pushes toward fewer, larger commits.
- **Keep the whole suite and every environment at push**, as from 2026-11-13 to 2026-12-09: 258.8 s on a change of one file, which the maintainer refuses.
- **`-n auto` to run the whole suite locally**: without psutil it starts one worker per logical core, 24 on the maintainer's machine, which takes every core of a machine already running other work and differs from the CI.
- **pytest-xdist at push**: across four workers the suite still took 96 to 108 s on the same loaded machine, above a minute, and the environments of the packages would still run.
- **pytest-testmon to run the tests a change concerns**: the most used tool for it, MIT, maintained, 2.4.2 on 2026-12-08. It selects against the `.testmondata` of the last run in the same checkout, not against the pushed range, so each new worktree, as agents use, runs the whole suite at its first push; it tracks Python files only, while the architecture tests read `pyproject.toml`, the alint and ast-grep rules and the layout, and pytest-bdd reads the `.feature` files; and it records nothing while coverage runs, so the suite would need a second configuration without coverage.
- **The tests and the environments of the members a change touches and of their dependents**, from the graph of the uv workspace: uv offers no command that lists the members a change affects, so it would be a script of our own mapping paths to members and walking `uv tree --invert`; a change of the kernel, of a contract or of the testing package concerns nearly every member and the core, whose tests are most of the suite, so the slow cases would stay slow, and the coverage threshold, global, could not be checked on a part.
- **The environments of the changed members only**, with the hook passing its files: the same script of our own, and a change of a shared member still concerns most of them.
- **Rely on CI only for every check**: the commit checks take seconds and catch most mistakes before a commit, so they stay.
