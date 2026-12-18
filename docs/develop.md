# Develop

Once the [development environment is set up](../CONTRIBUTING.md#set-up), [prek](https://prek.j178.dev) checks every commit with Ruff, basedpyright in its strictest mode, the import-linter contracts, the purity of the domains and the choice of adapters with ast-grep, deptry, the lockfile, ShellCheck, gitleaks and the spelling with typos; the hygiene of every text file (final newline, trailing whitespace, merge conflict markers, large files, TOML and YAML syntax) with pre-commit-hooks, `pyproject.toml` with validate-pyproject, and the workflows with actionlint and zizmor; every commit message against [Conventional Commits](https://www.conventionalcommits.org) with commitizen; and, before every push, the same checks again on the files it pushes and the dependencies with `uv audit`. The CI runs them all on every pull request, in the merge queue and on `main`, with what runs in CI only: the tests, with full branch coverage and a time limit, and each package in its own environment, in lots of members, with its deptry, its tests and the allow-list of licences of pip-licenses ([ADR-017](decisions/ADR-017-the-test-suite-and-the-environments-of-the-packages-run-in-ci-not-on-commit-or-push.md)), and, in jobs of their own beside them, the tests that load a real engine. Each package is also tried with the `lowest-direct` resolution of its dependencies, weekly and on demand, which blocks no merge until the first release on PyPI (#17).

```bash
uv run prek run --all-files --hook-stage pre-push
uv run pytest -n 4
scripts/package-environments.sh
uv run mutmut run
```

The tests that load a real engine, such as a model to download, carry the `integration` marker, which `uv run pytest` leaves out: the jobs `integration-tests` and `integration-packages` of `Checks` run them beside the fast stage, on models cached from `main` for a week, and they block a merge like every other check ([ADR-079](decisions/ADR-079-a-test-that-loads-a-real-engine-runs-in-a-job-of-its-own-and-blocks-a-merge.md)). Run them yourself after a change of a model, of its revision or of the examples of a route:

```bash
uv run pytest -m integration --no-cov
```

An adapter of an external system, such as the agent reached over ACP, an MCP server or the Mumble server, is tried at every pull request on a fake of that system written by hand in its tests, which runs the conformance suite of its port in the fast stage and blocks a merge. Everything real of the system runs in its contract tests, marked `contract`: the same conformance suite on a server the test starts locally, the official server of the protocol's SDK, the daemon of a declared system package such as `mumble-server`, or an official image of `containers`, and on the system where it runs, nightly and on demand in a workflow of its own, for as long as it needs. A real server varies with its version and the network, so it is tried at the pace of its own changes: it never blocks a merge, and a failure opens a `contract failure` issue with its report, or adds it to the one still open, so that the drift goes into the fake. A system that costs money or needs a paid account, such as OpenAI or Sentry, is never reached. A trial of the whole bridge stays a trial by hand.

Besides example tests, [Hypothesis](https://hypothesis.readthedocs.io) checks properties of the domains over generated cases, and [mutmut](https://mutmut.readthedocs.io) injects faults into the domains to check the tests catch them; a weekly workflow lists the surviving mutants in its summary and fails if any survives. A line whose mutants change no behaviour, and that no test or simpler code can get rid of, carries `# pragma: no mutate`, alone on its line. [Renovate](https://docs.renovatebot.com) keeps the dependencies, the actions, the actionlint hook and the images of `containers`, on which the contract tests run, up to date.

## Issues

Bugs, questions and ideas are welcome as [issues](https://github.com/tin-can-agents/aican/issues). For a bug, [Diagnose](diagnose.md) says which log lines help; the log holds what was said to the bridge, so remove anything private before pasting it.

Before a large change, open an issue to talk about it first.

## Propose a change

- Work on a branch named after the change's [Conventional Commits](https://www.conventionalcommits.org) type, such as `fix/log-dismissed-sounds`, and keep one change per pull request.
- Write each commit message as a Conventional Commit: a lower-case subject without a final period, and a body that says why.
- Sign your commits ([how](https://docs.github.com/en/authentication/managing-commit-signature-verification/signing-commits)). The working branches and `main` only accept signed commits; the commit that reaches `main` is the squash of your pull request, which GitHub signs.
- Cover the change with tests: branch coverage stays at 100 %. Keep the README and the documentation in step with what the code does.
- When the change picks a library, a protocol or a rule, or sets aside a plausible alternative, record it in an ADR in [`docs/decisions`](decisions).
- Never bypass the hooks with `--no-verify`.

Then open a pull request against `main`. Its body becomes the message of the commit that reaches `main`, so it says why the change is made. When the pull request settles an issue, its body closes it with a keyword, such as `Closes #12`, rather than a commit message, which does not reach `main`; when the issue must stay open, such as one waiting for a trial in real use, it links it with `Refs #12`. The [template](../.github/pull_request_template.md) starts with that line. Both CI jobs, `checks` and `secrets`, must be green.

## Rule changes

A change to a rule or a setting of the repository, such as a check, a linter, the architecture's constraints or an instruction of `AGENTS.md` or of this guide, is justified in its commit message and in the body of its pull request. It is not held back for an approval: once it reaches `main`, CI opens one issue labelled `rule change` for the push, which the maintainer reviews afterwards. The merge queue pushes a pull request as one squashed commit, titled after the pull request with its number and carrying its body as message, so the issue is named after that commit. It holds a section for each commit of the push that changes a rule: its subject, its justification, which is the paragraph of its message that starts with `Rule change:`, or its whole body when it has none, its rule files and their difference. For a merged pull request, that justification is the `Rule change:` paragraph of its body. To keep the issue within GitHub's 65,536 characters, the smaller differences stay whole and the larger ones are cut, with a link to the whole comparison. A push that changes no rule opens no issue. The files it watches are those that `.github/repository-files.json` classifies under `rules`. Neither the commit's message nor its author leaves a file out: only its content does. A file is left out when the commit only raises version numbers in it, such as the updates of Renovate:

- in a workflow, the SHA and the `# vX.Y.Z` of a `uses:` whose action stays the same, to a higher version whose tag, on the action's GitHub repository, points to that SHA;
- in `.pre-commit-config.yaml`, the SHA and the `# frozen: vX.Y.Z` of a `rev`, line for line so that its hook's repository stays the same, to a higher version whose tag, on that GitHub repository, points to that SHA;
- in `pyproject.toml`, the versions of the dependencies, extras and dependency groups, with every other setting unchanged: each requirement keeps its name, its extras, its markers and its operators, and each `>=`, `>`, `==` or `~=` moves to a higher version, by the version rules of Python packages; a requirement with no version may gain a lower bound, `>=` or `>`.

Anything else opens the issue: a lower or equal version, a changed or removed operator, any other specifier, a tag that cannot be read or that points elsewhere, or any other change in the same file.

## Tools, AI included

Use whatever tools you like, AI included: an AI is a tool like any other, on the same footing as an IDE, a keyboard and a mouse. You are responsible for what you submit and must understand it; the same checks and the same review apply, whatever helped write it.

To report a vulnerability, do not open an issue: follow the [security policy](../SECURITY.md).

## Merging

Every change goes through a pull request on a branch named after its Conventional Commits type, such as `feat/…` or `fix/…`. `main` requires signed commits, a linear history and both CI jobs green, and takes pull requests only through GitHub's merge queue ([ADR-061](decisions/ADR-061-the-secrets-job-runs-the-gitleaks-command-line-and-the-checks-run-in-a-merge-queue.md)). The queue runs both checks again on the pull request applied to the latest `main`, then squashes it into one commit signed by GitHub, titled after the pull request with its number and carrying its body as message; there is never a merge commit. A pull request that settles an issue closes it with `Closes #N` in its body, which the squashed commit carries to `main`.

When `main` has moved on, the branch is first rebased onto it with signatures; then, once both checks pass on its head, the pull request joins the queue:

```bash
git fetch origin
git switch feat/something
git rebase --gpg-sign origin/main
git push --force-with-lease origin feat/something
gh pr checks feat/something --watch
gh api graphql -f id="$(gh pr view feat/something --json id --jq .id)" \
  -f query='mutation($id: ID!) { enqueuePullRequest(input: {pullRequestId: $id}) { mergeQueueEntry { position } } }'
```

Only the pull request's branch is force-pushed, with `--force-with-lease` so that a commit pushed by someone else is never overwritten. `main` only moves forward and is never force-pushed. GitHub marks the pull request as merged once the queue has pushed its commit to `main`.
