# ADR-048 — Each push that changes a rule opens one issue, reviewed after the fact

**Date**: 2026-11-30
**Status**: accepted

## Context

Decision 16 of #89 set how the rules of the repository change: a change to a check, a linter, the architecture's constraints or an instruction is not held back for an approval. It is justified in its commit message, and once it reaches `main`, CI opens an issue labelled `rule change` with the justification, the files and the difference, which the maintainer reviews afterwards. The mechanism came from Untracked Maps, which reports only the last commit of a push; #89 asked instead for every commit of a push, one issue per commit concerned. The files watched are those that `.github/repository-files.json` classifies under `rules`, and an alint rule fails on any entry at the root that the registry does not classify. #148 then left out a file only when the commit merely raises version numbers in it, such as Renovate's updates, so that no subject or author can skip the review.

A pull request often holds several commits that change a rule: the change, its tests, the decision that records it. On 2026-11-30 the night's merges opened several issues for each decision: the maintainer reviewed each decision in pieces, spread over issues closed one by one.

Pull requests are merged through GitHub's merge queue, one at a time, each squashed into one commit titled after the pull request with its number and carrying its body as message, as the [Merging](../../README.md#merging) section of the README says, so one push to `main` brings one merged pull request.

## Decision

- **Rule changes are still reviewed after the fact.** Nothing is held back for an approval; the issue is opened once the change is on `main`.
- **One issue per push.** The Rule change workflow gathers every commit of the push that changes a rule file, with the same registry and the same exclusion of commits that only raise versions, and opens one issue for them. A push that changes no rule opens none.
- **Named after the pull request** whose head the push brings, found on GitHub's API, or else after the commit or the range pushed.
- **A section per commit**, with its justification taken from its message, its rule files and its difference.
- **Within GitHub's limit.** The differences are cut to fit an issue's body, with a link to the comparison of the whole push.

## Consequences

- One issue per merged pull request: the maintainer reviews a decision as a whole, in the squashed commit and the justification of the pull request's body, and closes one issue for it.
- A direct push of several commits, or a push that brings several pull requests at once, also opens a single issue, titled after the range when no pull request has its head.
- A large pull request shows its differences cut; the whole one is a link away, on the comparison view.
- Finding the pull request depends on GitHub's API answering during the run; when it does not, the issue is still opened, titled after the commit or the range.
- A commit message that states its rule change in a `Rule change:` paragraph gives the reviewer that paragraph alone; a message without one is shown whole, as before.

## Alternatives considered

- **One issue per commit**, as decision 16 of #89 set: each issue is small, but one decision spreads over several issues.
- **One issue per day**: groups the changes of unrelated pull requests, delays the review until the day ends, and needs a scheduled workflow that tracks what it already reported.
- **A label on the pull request before merging**: brings back a step before the merge, which #89 chose not to require, and rests on someone applying the label, while the workflow decides from the content of the files alone.
