# ADR-008 — Dev tools from uv and official hooks, pinned with their version

**Date**: 2026-11-10
**Status**: accepted; amended on 2026-12-10: prek itself, which the git hooks call, is pinned in `mise.toml` and launched through `mise exec` rather than taken from the venv; amended on 2026-12-20: gitleaks, which the commit hook called from the system, comes from its official hook too

## Context

The checks run through prek, locally and in CI. Until now every tool was a Python package in the dev dependencies, run by a local hook through `uv run --frozen`: uv's `exclude-newer` refuses versions younger than the release age it sets, `uv audit` checks them, and Renovate updates them with the same delay.

Issue #19 adds tools that are not written in Python. zizmor publishes its own wheels on PyPI. actionlint does not: its author publishes Go binaries, a Docker image and an official prek and pre-commit hook. The only package on PyPI, actionlint-py, is a third-party wrapper.

A remote hook is pinned by its `rev`, and the workflows pin their actions by `uses:`. A tag can be moved after the fact; a full commit SHA cannot. But the repository bans comments in code and configuration, and both Renovate managers learn the version of a SHA pin from a comment next to it. The [pre-commit manager](https://docs.renovatebot.com/modules/manager/pre-commit/) reads `rev: <sha>  # frozen: vX.Y.Z`, as written by `pre-commit autoupdate --freeze`. The [github-actions manager](https://docs.renovatebot.com/modules/manager/github-actions/) reads `uses: owner/repo@<sha> # vX.Y.Z`, and skips a bare SHA because it cannot tell which tag the commit belongs to. The action pins carried no version, so Renovate had never updated them.

## Decision

- A tool published on PyPI by its author is a dev dependency, run by a local hook through `uv run --frozen`, and in CI by the same command.
- A tool whose author publishes no Python package comes from the author's official prek hook as a remote repository: actionlint, `rhysd/actionlint`, hook `actionlint`, which the CI runs through `uv run --frozen prek run --all-files actionlint`, and, amended on 2026-12-20, gitleaks, `gitleaks/gitleaks`, hook `gitleaks`. The commit hook called a system `gitleaks`, which every contributor installed by hand, at a version nothing pinned and Renovate never updated.
- Remote hooks and actions are pinned to a full commit SHA followed by their version, in the format Renovate reads: `# frozen: vX.Y.Z` after a `rev`, `# vX.Y.Z` after the SHA of a `uses:`. Renovate's pre-commit manager is enabled (`:enablePreCommit`) and keeps the `minimumReleaseAge` of `renovate.json`.
- Comments stay banned in code and configuration, with one exception: these version annotations, read by tools next to a pinned digest. Nothing else may follow them.
- Amended on 2026-12-10: the git hooks run the prek pinned in `mise.toml`, installed by `mise exec -- prek install --hook-command 'mise exec -- prek'`. Each hook launches `mise exec -- prek`, which runs the version of `mise.toml` in the worktree of the commit, installed from the author's GitHub release, its checksum and GitHub artifact attestation verified. Renovate's [mise manager](https://docs.renovatebot.com/modules/manager/mise/), enabled by default, upgrades that version with the `minimumReleaseAge` of `renovate.json`. prek stays a dev dependency, which `uv run prek` and the CI use. Every worktree shares the hooks of `.git/hooks/`, and a hook installed by a bare `prek install` keeps the absolute path of that prek. On 2026-12-09 and 2026-12-10, a `uv run prek install` run from a short-lived worktree pointed the shared hooks at that worktree's venv; once the worktree was removed, every commit failed with `prek: not found`.

## Consequences

- One path for every Python tool: locked in `uv.lock`, delayed by the same release age, audited and updated by Renovate.
- actionlint and gitleaks are built from source by prek: on first use, prek downloads the latest Go toolchain that satisfies the tool's `go.mod` from go.dev, then runs `go install`. No system Go is needed, locally or in CI, but the toolchain version is not pinned and no release-age delay applies to it, and the first run needs network access to go.dev, the Go module proxy and github.com.
- Renovate updates both the hook and the actions, SHA and version together. A pin without its annotation would be left behind for good, silently.
- actionlint runs ShellCheck on `run:` blocks only if `shellcheck` is on the `PATH`. Under `uv run prek` and in CI, the dev dependency `shellcheck-py` provides it. The git hook calls prek directly, so a commit made outside the virtual environment skips ShellCheck on the workflows without warning. A system ShellCheck, from the distribution's official package, is therefore recommended but optional: without it the commit hook still passes, and CI checks the `run:` blocks on every pull request. `AGENTS.md` and `CONTRIBUTING.md` say so. A third-party Go port of ShellCheck as an `additional_dependencies` of the hook was set aside, for the same reason as actionlint-py.
- The ban on comments now has an exception, kept narrow so that reasoning still goes in commit messages and ADRs.
- The git hooks hold no path to a venv or to a version of prek, and work in every worktree. An upgrade of prek in `mise.toml` reaches them at the next commit, with no step by hand: `mise exec` installs the new version on first use, which needs network access to github.com. Each worktree runs its own `mise.toml`, so a branch keeps the prek it was written for. mise is a prerequisite, and `~/.local/bin` must be on the `PATH`, since some hooks run their tool through `uv run`.
- prek has two pins, `mise.toml` for the hooks and `uv.lock` for `uv run prek` and the CI. Renovate updates both, in the same weekly group for minor and patch releases; the lock file maintenance may move `uv.lock` alone, so the two may differ by a release until the next group.
- `.pre-commit-config.yaml` declares no `minimum_prek_version`: the hooks run the exact version of `mise.toml`, and a minimum raised by hand would only lag behind it.

## Alternatives considered

- **actionlint-py**, as a dev dependency like the other tools. It is a third-party wrapper that ships no wheel: installing it downloads the actionlint binary from GitHub and checks it against a SHA-256 it carries. It adds a trust in a maintainer who is not actionlint's author, and network access at install time.
- **A bare SHA**, with no annotation, which keeps the configuration free of comments. Renovate cannot tell its version: the github-actions manager skips it, and the pre-commit manager reads the SHA as a tag name that matches no release. The pins would never be updated.
- **A tag**, such as `rev: v1.7.12`, which Renovate updates natively and which shows the version without a comment. A tag can be moved to other code after review, which a SHA rules out.
- **prek from the venv of each checkout**, through `uv run prek install`, as for every other tool. The hooks are shared by every worktree and keep the path of the venv that installed them: they break as soon as that checkout is removed.
- **prek as a global tool**, `uv tool install prek==<version of uv.lock>`, with `minimum_prek_version` in `.pre-commit-config.yaml` raised by hand at each upgrade. The hooks survive the worktrees, but Renovate updates neither the global tool nor the minimum, which detects only a global prek older than itself, and nothing while it lags behind the lock.
- **A bare `prek install` with prek from mise**: the hooks keep the path of the installed version, under `~/.local/share/mise/installs/prek/<version>/`, not of mise's shim. After an upgrade they keep running the old version until `mise prune` removes it, then fall back to whatever `prek` the `PATH` holds, or fail with `prek: not found`.
- **A Renovate custom manager** that raises `minimum_prek_version` with the lock, through a regex on the line and the PyPI datasource. It would not cover the lock file maintenance, which upgrades prek in `uv.lock` without going through the managers, and it adds a configuration to keep in step with the file it matches.
- **A check of the version of prek against `uv.lock`**, by a local hook or a script. mise and prek already offer the standard means; a custom check would duplicate them.
