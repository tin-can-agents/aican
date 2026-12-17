# ADR-085 — The bridge writes transport.adapter to its settings file only on request

**Date**: 2026-12-17
**Status**: accepted

## Context

Until now the settings file was only read: a person writes it, the bridge reads it at start and at each reload ([ADR-045](ADR-045-the-bridge-reloads-its-free-settings-on-sighup.md)). `aican transport use` lets a person choose the transport of the running bridge for the session ([ADR-046](ADR-046-the-users-programs-drive-the-bridge-on-the-session-bus-and-the-bridge-sets-the-priority-of-what-is-heard.md)), through the same switch as a reload that names another transport ([ADR-047](ADR-047-a-reload-rebuilds-the-voice-the-music-and-the-files-between-turns.md)), and forgets it when the session ends. To keep that choice for every next session, the person still had to open the file and edit `[transport] adapter` by hand.

firewalld faces the same need and answers it with two layers: a change applies to the running daemon only, unless `--permanent` writes it to the configuration, in which case it does not apply to the running daemon until a reload. The settings file of the bridge is written by a person, with comments and a layout of their own, and it may hold changes not yet reloaded.

## Decision

- **Ephemeral by default, `--permanent` on request.** `aican transport use <name>` keeps the choice of the session, as before. With `--permanent`, a flag named after firewalld's, the command also writes `transport.adapter` to the settings file it reads, the one `--config` names, since that is the file the running bridge was launched with ([ADR-068](ADR-068-one-aican-command-built-with-click-and-rich.md)).
- **The running bridge switches first.** Unlike firewalld, `--permanent` also applies at once: the command asks the running bridge to switch on the session bus, as without the flag, and writes the file only once the bridge has switched, or already ran on the transport. A transport the bridge refuses or cannot open is never written. When no bridge answers, because it sleeps or is stopped, the command writes the file alone, and says so with the reason.
- **No reload is asked.** The command sends no SIGHUP: a reload would also apply every other change left in the file. The session choice already holds the transport over the file, so the file and the running bridge agree without one.
- **Only this setting, and only from this command.** The bridge never writes its settings file on its own, and no other setting is written: no generic writer of the settings exists.
- **The value must hold.** The name must be among `transport.allowed` of the file, as without the flag. `--permanent` is refused while `AICAN_TRANSPORT__ADAPTER` is set, since the environment wins over the file at every start and reload ([ADR-045](ADR-045-the-bridge-reloads-its-free-settings-on-sighup.md)) and what the command writes would never apply.
- **Written with tomlkit, in place, atomically.** tomlkit, under the MIT licence, parses the file into a document that keeps its comments, blank lines, order and quoting, so that only the value changes; a file without a `[transport]` table gains one. It is the only module of the core that imports it, as its `protected` contract says ([ADR-041](ADR-041-only-the-adapters-that-declare-a-tool-import-it.md)). The new text goes to a draft beside the file, which takes the mode of the file, 600 for a new one since the file holds passwords, then replaces it, so that a bridge reading it meanwhile never sees half of it. A link is followed, so that a file kept elsewhere stays linked.

## Consequences

- A person keeps a transport for every next session with one command, and finds their file as they left it but for one value.
- The settings file is no longer only read: `aican transport use --permanent` writes one key of it. A person editing the file at the same moment may lose one of the two changes, as with any two writers of one file.
- A bridge that sleeps or is stopped takes the transport when it next reads its file; a bridge that does not answer on the session bus while it runs, such as one older than the command or one with its local control off, is not switched, and the command says why.
- The core depends on one more package, tomlkit, checked against the allow-list of licences.

## Alternatives considered

- **A file of additions beside the settings, read over them, as systemd's drop-ins**: the file a person reads would no longer say which transport the bridge takes, and a second file to merge at each reload adds a source of truth for one key.
- **tomli-w, with tomllib to read**: it writes a dictionary, so the comments and the layout of the file would be lost at the first write.
- **A flag named `--save` or `--persist`**: firewalld, the tool closest to this layering of a running and a stored state, names it `--permanent`, and a person who knows it finds the same word.
- **Writing first, then sending SIGHUP**: the reload would also apply the other changes waiting in the file, and a transport that cannot open would be left in the file.
- **Writing the file from the bridge, through a D-Bus method**: the bridge would need to know where it may write and with which rights, where the command already runs as the person, on the file it names.
