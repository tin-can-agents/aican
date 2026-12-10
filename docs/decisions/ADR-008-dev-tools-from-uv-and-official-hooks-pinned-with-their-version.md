# ADR-008 — Dev tools from uv and official hooks, pinned with their version

**Date**: 2026-11-10
**Status**: accepted; amended on 2026-12-10: prek itself, which the git hooks call, is installed as a global tool with uv rather than taken from the venv, and `.pre-commit-config.yaml` declares its minimum version

## Context

The checks run through prek, locally and in CI. Until now every tool was a Python package in the dev dependencies, run by a local hook through `uv run --frozen`: uv's `exclude-newer` refuses versions younger than the release age it sets, `uv audit` checks them, and Renovate updates them with the same delay.

Issue #19 adds tools that are not written in Python. zizmor publishes its own wheels on PyPI. actionlint does not: its author publishes Go binaries, a Docker image and an official prek and pre-commit hook. The only package on PyPI, actionlint-py, is a third-party wrapper.

A remote hook is pinned by its `rev`, and the workflows pin their actions by `uses:`. A tag can be moved after the fact; a full commit SHA cannot. But the repository bans comments in code and configuration, and both Renovate managers learn the version of a SHA pin from a comment next to it. The [pre-commit manager](https://docs.renovatebot.com/modules/manager/pre-commit/) reads `rev: <sha>  # frozen: vX.Y.Z`, as written by `pre-commit autoupdate --freeze`. The [github-actions manager](https://docs.renovatebot.com/modules/manager/github-actions/) reads `uses: owner/repo@<sha> # vX.Y.Z`, and skips a bare SHA because it cannot tell which tag the commit belongs to. The action pins carried no version, so Renovate had never updated them.

## Decision

- A tool published on PyPI by its author is a dev dependency, run by a local hook through `uv run --frozen`, and in CI by the same command.
- A tool whose author publishes no Python package comes from the author's official prek hook as a remote repository. actionlint is the only one: `rhysd/actionlint`, hook `actionlint`. The CI runs it through `uv run --frozen prek run --all-files actionlint`.
- Remote hooks and actions are pinned to a full commit SHA followed by their version, in the format Renovate reads: `# frozen: vX.Y.Z` after a `rev`, `# vX.Y.Z` after the SHA of a `uses:`. Renovate's pre-commit manager is enabled (`:enablePreCommit`) and keeps the `minimumReleaseAge` of `renovate.json`.
- Comments stay banned in code and configuration, with one exception: these version annotations, read by tools next to a pinned digest. Nothing else may follow them.
- Amended on 2026-12-10: the git hooks call prek installed once as a global tool, `uv tool install prek==<version of uv.lock>`, then `prek install` from the main checkout. prek stays a dev dependency, which `uv run prek` and the CI use. Every worktree shares the hooks of `.git/hooks/`, and each hook keeps the absolute path of the `prek` that installed it. On 2026-12-09 and 2026-12-10, a `uv run prek install` run from a short-lived worktree pointed the shared hooks at that worktree's venv; once the worktree was removed, every commit failed with `prek: not found`.
- Amended on 2026-12-10: `.pre-commit-config.yaml` declares `minimum_prek_version`, equal to the version of prek in `uv.lock`. prek reads it before running any hook and refuses to run, with the required and the installed version in its message, when the installed prek is older. A global prek left behind after an upgrade of the lock then fails at the next commit instead of drifting silently. The minimum is raised by hand, in the same pull request as the upgrade of prek in `uv.lock`.

## Consequences

- One path for every Python tool: locked in `uv.lock`, delayed by the same release age, audited and updated by Renovate.
- actionlint is built from source by prek: on first use, prek downloads the latest Go toolchain that satisfies actionlint's `go.mod` from go.dev, then runs `go install`. No system Go is needed, locally or in CI, but the toolchain version is not pinned and no release-age delay applies to it, and the first run needs network access to go.dev, the Go module proxy and github.com.
- Renovate updates both the hook and the actions, SHA and version together. A pin without its annotation would be left behind for good, silently.
- actionlint runs ShellCheck on `run:` blocks only if `shellcheck` is on the `PATH`. Under `uv run prek` and in CI, the dev dependency `shellcheck-py` provides it. The git hook calls prek directly, so a commit made outside the virtual environment skips ShellCheck on the workflows without warning. A system ShellCheck, from the distribution's official package, is therefore recommended but optional: without it the commit hook still passes, and CI checks the `run:` blocks on every pull request. `AGENTS.md` and `CONTRIBUTING.md` say so. A third-party Go port of ShellCheck as an `additional_dependencies` of the hook was set aside, for the same reason as actionlint-py.
- The ban on comments now has an exception, kept narrow so that reasoning still goes in commit messages and ADRs.
- The git hooks no longer depend on the venv of any checkout, and work in every worktree. prek is the one tool used outside `uv run`: its global version must follow `uv.lock`, by `uv tool install --force prek==<version>` after each upgrade, and Renovate does not update it. `~/.local/bin` must be on the `PATH`, since some hooks run their tool through `uv run`.
- `minimum_prek_version` detects only a global prek older than the minimum, never a newer one: a global prek ahead of `uv.lock` runs without warning. It detects nothing either while the minimum lags behind the lock. Renovate does not raise it: its pre-commit manager reads the `rev` of remote hooks only, and `renovate.json` declares no custom manager. Whoever merges an upgrade of prek, from Renovate's weekly group or from its lock file maintenance, raises the minimum to the new version in the same pull request.
- prek's message suggests `uv tool upgrade prek`, which installs the latest release rather than the version of `uv.lock`, without the release-age delay of `exclude-newer`. The command to run stays `uv tool install --force prek==<version of uv.lock>`.

## Alternatives considered

- **actionlint-py**, as a dev dependency like the other tools. It is a third-party wrapper that ships no wheel: installing it downloads the actionlint binary from GitHub and checks it against a SHA-256 it carries. It adds a trust in a maintainer who is not actionlint's author, and network access at install time.
- **A bare SHA**, with no annotation, which keeps the configuration free of comments. Renovate cannot tell its version: the github-actions manager skips it, and the pre-commit manager reads the SHA as a tag name that matches no release. The pins would never be updated.
- **A tag**, such as `rev: v1.7.12`, which Renovate updates natively and which shows the version without a comment. A tag can be moved to other code after review, which a SHA rules out.
- **prek from the venv of each checkout**, through `uv run prek install`, as for every other tool. The hooks are shared by every worktree and keep the path of the venv that installed them: they break as soon as that checkout is removed.
- **A Renovate custom manager** that raises `minimum_prek_version` with the lock, through a regex on the line and the PyPI datasource. It would not cover the lock file maintenance, which upgrades prek in `uv.lock` without going through the managers, and it adds a configuration to keep in step with the file it matches.
- **A check of the global version against `uv.lock`**, by a local hook or a script. prek already offers the standard field; a custom check would duplicate it.
