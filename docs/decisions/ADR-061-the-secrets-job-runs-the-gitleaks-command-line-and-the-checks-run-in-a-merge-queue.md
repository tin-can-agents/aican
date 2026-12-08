# ADR-061 — The secrets job runs the gitleaks command line, and the checks run in a merge queue

**Date**: 2026-12-05
**Status**: accepted

## Context

The repository moved from a personal account to the tin-can-agents organisation. The `secrets` job ran `gitleaks/gitleaks-action` v3.0.0, which exits with an error when the owner of the repository is an organisation and no `GITLEAKS_LICENSE` secret is set, and which accepts only the `push`, `pull_request`, `workflow_dispatch` and `schedule` events.

The `main` ruleset requires the checks `checks` and `secrets` by name. A merge queue builds each group on a temporary branch and asks for the required checks with a `merge_group` event: a workflow that does not listen to it never reports, and the group never merges.

The `main` ruleset also requires signed commits and a linear history. A linear history refuses merge commits. GitHub cannot sign the commits it rebases onto the base branch, since it does not hold their committers' keys, so they arrive without a verified signature; the single commit it makes when it squashes a pull request, it signs itself.

## Decision

- The `secrets` job keeps its name and runs the gitleaks command line, the same tool as the commit hook. It downloads the archive of a pinned release from the official gitleaks/gitleaks releases and refuses it unless its SHA-256 matches the one in the workflow, the checksum the release publishes.
- It scans the commits the event brings, whatever the event.
- The `Checks` workflow also runs on `merge_group` with `checks_requested`, so that both required checks report in a merge queue.
- Pull requests reach `main` only through the merge queue, which squashes each one into a single commit signed by GitHub, whose message is the pull request's title and body. Squash is the only merge method the rulesets allow, for the pull requests and for the queue alike; there is never a merge commit.
- The queue builds up to three pull requests at once and merges one at a time. Each entry is checked on the pull requests ahead of it applied to the latest `main`, so the next ones are already checked when the first one merges; each push to `main` still brings a single pull request.

## Consequences

- The secret scan needs no licence and no token, and works for every event of the workflow.
- Renovate does not update the version and the checksum of gitleaks: they are raised by hand, from the checksum file of the new release.
- A merge queue on `main` can require `checks` and `secrets` as they are.
- Pull requests queued together wait for one run of the checks instead of one after another. When an entry fails, the queue removes it and builds again the ones behind it, so a failure costs the runs already started.
- Each merged pull request remains one commit and one push on `main`, which the one issue per push of rule changes (ADR-048) relies on.
- Every commit on `main` is verified and the history stays linear, one commit per pull request, without a signing key on the maintainer's side at merge time.
- Only the pull request's body reaches `main`: the commits of the branch, their messages included, do not, so whatever the merge must carry, such as a keyword that closes an issue or a `Rule change:` paragraph, goes in the body.
- The commits of a branch must still be signed: GitHub checks them before it squashes, and an unsigned one blocks the merge.

## Alternatives considered

- **A queue that builds one entry at a time**: no run is ever wasted, but each pull request waits for the full checks of every one ahead of it.
- **Merging several entries in one push**: fewer pushes to `main`, but one push would bring several pull requests, and their rule changes would share one issue.
- **A gitleaks licence stored as a secret**: keeps the action, but it adds a secret to manage, and the action would still fail on `merge_group`.
- **Another action that wraps gitleaks**: one more third party between the workflow and the tool, for a download and one command.
- **A PyPI package of gitleaks, through uv like the other tools (ADR-008)**: gitleaks publishes none.
- **A merge commit**: keeps each commit of the branch, but the linear history of `main` refuses it.
- **Rebase by GitHub**: keeps each commit of the branch on a linear history, but the rebased commits are not signed, and `main` refuses them.
- **A fast-forward of `main` from a local clone, after a signed rebase**: keeps each commit and its signature, but it bypasses the queue, so the checks never run on the change applied to the latest `main`, and it needs a push to `main` by hand.
