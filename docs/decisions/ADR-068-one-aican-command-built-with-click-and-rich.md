# ADR-068 — One aican command, built with Click and Rich

**Date**: 2026-12-09
**Status**: proposed

## Context

The bridge shipped one executable per command, in the core and in the Claude Code adapter: `aican-channel`, `aican-assistant-launch`, `aican-authorize`, `aican-sheets`, `aican-serve-tool` and `aican-reload` in the core, the hooks and `aican-claude-settings` in the adapter, each parsing its arguments with `argparse`. A person running the bridge had to know them all, and an adapter had no way to offer a command of its own.

The maintainer decided on 2026-12-07 (#387, decisions 11 and 12) and named the commands on 2026-12-08 (#400): one command, `aican`; a command of the core written noun then verb; a command of an adapter written `aican <port> <adapter> <verb>`, registered in an entry point group `aican.commands` and satisfying a `Command` protocol of the kernel; a complete help at every level; Click for the command line, with Rich for the output; no question without a terminal; and a command that nobody types stays an executable of its own.

## Decision

**One command, `aican`.** The core declares it in its `[project.scripts]`, as a Click group. A command of the core is a noun, then a verb: `aican tools refresh` draws up the command sheets again, as `aican-sheets` did, and `aican settings reload` asks the running bridge to reload its settings, as `aican-reload` did. Both executables are gone, without a transition, since nothing is published yet.

**A command of an adapter** is written `aican <port> <adapter> <verb> [parameters]`. Its package registers it in the entry point group `aican.commands`, under a name that starts with its port and its adapter, `<port>.<adapter>.`, spelled as the identifiers of the port's group and of the adapter's entry point, and the symbol lives in the package's `commands/`, one command per file. A command is a composition root like `adapter.py`: it imports the kernel, its contract, `settings.py`, `domain/` and `implementation/`, never `adapter.py` nor the core.

**Click for the command line, Rich for the output.** Click is the most used library for command lines in Python and builds the help of every level from what each command and option declares. Rich writes what a command says, without wrapping a line nor reading markup in a path.

**A complete help.** `aican --help`, the help of each noun and that of each verb say what it does, and every option says what it is for.

**No question without a terminal.** A command asks a question only when its input is a terminal. Without one, the question is left unanswered, as at the end of the input, so that a script or an agent never waits on an answer: `aican tools refresh` then leaves a tool with a new or changed command out of reach until it is accepted again.

**An internal command stays apart.** A command internal to an implementation, that nobody types, stays an executable of its own in the package of its implementation, declared in its `[project.scripts]`, and is not reached through `aican`: Claude Code's hooks and `aican-claude-settings` in the Claude Code adapter.

**Checks.** `tests/architecture/test_workspace.py` refuses a `[project.scripts]` in a package, but for the internal executables listed by name, each of which fails once no longer declared, and lets an adapter register in `aican.commands` beside the group of its port. `tests/architecture/test_entry_points.py` refuses a command whose name does not start with the port and the adapter of its package, or whose symbol lives outside its `commands`, and does not ask a command for the conformance suite of a port. `tests/integration/test_adapter_loading.py` imports each registered command alone, as it does each adapter: it loads no engine and does no I/O.

## Consequences

- The documentation, the diagrams and the log of the bridge name `aican tools refresh` and `aican settings reload`.
- The core depends on Click and Rich, under the BSD-3-Clause and MIT licences.
- `aican-authorize`, `aican-channel`, `aican-assistant-launch` and `aican-serve-tool` are still executables of the core: `aican-channel` until ACP replaces it (#393), the others until their place is settled.
- No adapter registers a command yet: the `Command` protocol of the kernel and the dispatch of `aican.commands` come with the first one.

## Alternatives considered

- **argparse, kept.** It is in the standard library, but each executable builds its own parser, a subcommand of an adapter would need the core to know its arguments, and its help is plain.
- **Typer.** It builds on Click from type hints, but adds a layer over the library the commands would use anyway.
- **One executable per command, as before.** An adapter's command would be one more name on the `PATH`, and the help would be spread over as many executables.
- **Asking without a terminal, from whatever the input holds.** A script or an agent piping into a command would answer a question it never saw, or wait on one.
