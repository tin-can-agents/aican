# ADR-068 — One aican command, built with Click and Rich

**Date**: 2026-12-09
**Status**: proposed

## Context

The bridge shipped one executable per command, in the core and in the Claude Code adapter: `aican-channel`, `aican-assistant-launch`, `aican-authorize`, `aican-sheets`, `aican-serve-tool` and `aican-reload` in the core, the hooks and `aican-claude-settings` in the adapter, each parsing its arguments with `argparse`. A person running the bridge had to know them all, and an adapter had no way to offer a command of its own.

The maintainer decided on 2026-12-07 (#387, decisions 11 and 12) and named the commands on 2026-12-08 (#400): one command, `aican`; a command of the core written noun then verb; a command of an adapter written `aican <port> <adapter> <verb>`, registered in an entry point group `aican.commands`; a complete help at every level; Click for the command line, with Rich for the output; no question without a terminal; and a command that nobody types stays an executable of its own. The maintainer settled the remaining questions on 2026-12-09.

## Decision

**One command, `aican`.** The core declares it in its `[project.scripts]`, as a Click group. `--config`, the settings file, is an option of the group, given once, before the noun. A command of the core is a noun, then a verb, added straight to the group, as the coming `service` (#392) and `history` (#394) will be:

- `aican tools allow` and `aican tools deny` allow or refuse the named tools at once, without a question. Without a name, in a terminal only, `allow` and `deny` ask about each tool neither allowed nor refused; without a terminal, nothing is decided. The launcher runs `aican tools allow`.
- `aican tools list` shows each declared tool and its state: allowed, refused or pending.
- `aican tools refresh` draws up the command sheets again. A new or changed command is asked about in a terminal; `--accept-new` and `--refuse-new` answer beforehand; without either and without a terminal, nothing new is allowed.
- `aican settings reload` asks the running bridge to reload its settings.

`aican-authorize`, `aican-sheets` and `aican-reload` are gone, without a transition, since nothing is published yet. The tools a command acts on are positional arguments, several at once (`aican tools refresh vlc ha`), described in the epilog of the command's help.

**A command of an adapter is data.** It is a `Command` of the kernel's `commands` module: its name, its help, its parameters, each a `Parameter` with its name, its help, its kind (text, integer, number, flag or path), whether it is positional, repeated or required, and the function that runs it, which receives the adapter's tables of the settings and the values of its parameters and returns `Done` with the lines to say or `Failed` with a message. The adapter imports neither Click nor Rich. Its package registers the `Command` in the entry point group `aican.commands`, under `<port>.<adapter>.<verb>` spelled with the identifiers of the code, and the symbol lives in the package's `commands/`, one command per file; a command is a composition root like `adapter.py`: it imports the kernel, its contract, `settings.py`, `domain/` and `implementation/`, never `adapter.py` nor the core.

**The core builds the command line.** `registered_commands`, in the kernel's `discovery.py`, loads the group; the core turns each `Command` into a Click command under `aican <port> <adapter> <verb>`, spelled with dashes on the command line (`aican audio-source folder scan`) and with underscores in the code. Before running it, the core validates the settings file through the adapters' `problems`, as at the start of the bridge, and hands the command the table of its adapter in each section of its port, named by its path, such as `clips.source`.

**Rich only in a terminal.** Colours and tables are drawn only when the output is a terminal; redirected, or under `NO_COLOR`, the output is plain text, one line each. The help stays Click's own.

**Errors after Click.** A failure is a `ClickException`, exit code 1; a wrong use, such as a tool that is not declared or two options that exclude each other, a `UsageError`, exit code 2; the message goes to the error output.

**No question without a terminal.** A command asks only through `consent_of`, which asks only when its input is a terminal, and every question has an equivalent option or argument. An ast-grep rule refuses `input`, `click.prompt`, `click.confirm`, `rich.prompt` and `getpass` anywhere in the sources.

**A complete help.** Every command, noun and verb, says what it does, every option what it is for, and a command that takes arguments describes them in its epilog; a test walks the whole tree.

**An internal command stays apart.** A command internal to an implementation, that nobody types, stays an executable of its own, declared in the `[project.scripts]` of its package, and is not reached through `aican`. `tests/architecture/test_workspace.py` allows the core only `aican`, and refuses any other executable in any member but those named in `INTERNAL_EXECUTABLES`, each failing once no longer declared: Claude Code's hooks and `aican-claude-settings` in its adapter, and, until ACP replaces them (#393), `aican-channel`, `aican-assistant-launch` and `aican-serve-tool` in the core.

**Checks of the adapters' commands.** `tests/architecture/test_entry_points.py` refuses a command whose name does not start with the port and the adapter of its package, or whose symbol lives outside its `commands`; `tests/integration/test_adapter_loading.py` imports each registered command alone, which loads no engine and does no I/O.

## Consequences

- The core depends on Click and Rich, under the BSD-3-Clause and MIT licences.
- Click can be replaced, or the output drawn otherwise, without touching an adapter: only the core knows them.
- The documentation, the diagrams, the log of the bridge and the language packs name the new commands.
- No adapter registers a command yet; the first one is checked by the rules above as soon as it lands.

## Alternatives considered

- **argparse, kept.** It is in the standard library, but each executable builds its own parser, a subcommand of an adapter would need the core to know its arguments, and its help is plain.
- **Typer.** It builds on Click from type hints, but adds a layer over the library the commands would use anyway.
- **An adapter's command written with Click.** Every adapter would depend on Click, and leaving Click or changing the output would touch them all.
- **rich-click for the help.** One more dependency for the look of the help, which Click already writes complete.
- **Colours and tables whatever the output.** A pipe or a file would receive escape codes and box drawings.
- **`--config` on each command.** The same option repeated on every verb, and forgotten on a new one.
- **`--alias`, repeated.** Longer to type than the names themselves, for the one thing a tool command acts on.
- **Exiting with `sys.exit(message)`.** Click's exceptions already tell a failure from a wrong use, with the standard codes.
- **Asking without a terminal, from whatever the input holds.** A script or an agent piping into a command would answer a question it never saw, or wait on one.
- **One executable per command, as before.** An adapter's command would be one more name on the `PATH`, and the help would be spread over as many executables.
