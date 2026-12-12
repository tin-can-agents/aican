# ADR-026 — The CI runs each check in its own parallel job

**Date**: 2026-11-16, revised 2026-12-11 and 2026-12-12
**Status**: accepted

## Context

The `checks` job ran every check one after the other: file hygiene, `pyproject.toml`, the workflows, Ruff, basedpyright, the architecture contracts, the tests, the spelling, ShellCheck, `uv audit` and the commit messages. On the six runs of `Checks` on 2026-11-15, the job took 84 to 116 s, 96 s on average, and set the length of the run, since `secrets` ends in about 10 s.

On the run of 2026-11-15 at 23:17, the setup took 32 s (`libopus0` 5 s, setup-uv and its cache 23 s, `uv sync` 2 s), the tests 31 s with 3 s for the cache of the models, basedpyright 5 s and every other check under 3 s. A failure was only reported once the checks before it had passed, and a red run named one failing step.

By 2026-12-09 the `tests` job had become the longest by far: on the seven successful runs of `Checks` on `main` on 2026-12-08, it took 154 to 293 s, and pytest alone 127 to 263 s for up to 5473 tests, in series. The repository is public, so its jobs run on GitHub's standard Linux runner for public repositories, 4 vCPU and 16 GB of memory; a private repository gets 2 vCPU and 8 GB ([GitHub-hosted runners](https://docs.github.com/en/actions/reference/runners/github-hosted-runners)). ADR-017 records how the tests that failed only in parallel were found and fixed.

The `main` ruleset requires the status checks `checks` and `secrets` by name. GitHub counts a required check whose job was skipped as passed, so a job that only aggregates others must fail when any of them did not succeed.

## Decision

- Independent jobs run in parallel, one per kind of check, each with its own checkout, setup-uv with its cache and `uv sync`; `checks.yml` lists them and what each runs.
- The shared steps are written once, as YAML anchors in `checks.yml`, which GitHub Actions supports since September 2025.
- A last job keeps the name `checks`, runs `if: always()` after the others, and fails unless each of them succeeded, with [`re-actors/alls-green`](https://github.com/re-actors/alls-green). The ruleset keeps requiring `checks` and `secrets`, unchanged.
- The `tests` job runs pytest across four pytest-xdist workers, `pytest -n 4`: one per vCPU of the runner, written as a number so that the run does not depend on what the machine reports. Coverage is combined from the workers by pytest-cov, and the 100 % branch threshold holds as before.
- Mutation testing stays a weekly workflow of its own; the tests of a real engine are two more jobs of `checks.yml`, among the `needs` of `checks`.

## Consequences

- A run lasts about as long as its longest job, the tests, rather than the sum of every check.
- On the first run of `Checks` across four workers, on 2026-12-09, pytest took 96.6 s for 5473 tests, with 100 % branch coverage, and the `tests` job 139 s, against 127 to 263 s and 154 to 293 s in series the day before. The setup of each worker, which then loaded the models of its session fixtures, kept the gain below four times.
- The repository stays public, so the number of workers stays the four vCPU of its runner.
- Each failing check shows as its own red job, and the others still report.
- The runners spend more minutes in total, one setup per job; the repository is public, so they cost nothing.
- A new check goes into the job of its kind, or into a new job added to the `needs` of `checks`; a job missing from that list would not block a merge.

## Alternatives considered

- **A composite action in `.github/actions/setup`**: the usual way to share steps, but zizmor's `self-repository` audit asks for GitHub's `uses: $/…` syntax, which actionlint 1.7.12 rejects (rhysd/actionlint#711), so one of the two checks would have had to be turned off.
- **Listing every job in the ruleset**: no aggregating job, but every new or renamed job would need a change of the ruleset by hand.
- **A shell step comparing `needs.*.result`**: the same check without a third-party action, but the maintained action is the common practice and handles every result, cancelled and skipped included.
- **The tests in series**: no dependency, but the longest job waited for every test one after the other; pytest-xdist had been set aside for the risk of tests sharing state, which was measured and fixed instead.
- **`-n auto` or `-n logical`**: the same four workers on today's runner, but the count would follow whatever the machine reports, a different runner or a local machine with many cores, rather than a value written down and measured.
- **Splitting the tests over several jobs**: each job would pay its own setup, about half a minute, and the coverage of the shards would have to be combined in one more job.
