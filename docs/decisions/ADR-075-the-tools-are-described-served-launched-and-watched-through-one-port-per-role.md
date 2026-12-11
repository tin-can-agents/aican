# ADR-075 — The tools are described, served, launched and watched through one port per role

**Date**: 2026-12-11
**Status**: accepted

## Context

The control feature of the core describes, authorizes, serves and watches the user's tools. [ADR-036](ADR-036-command-sheets-are-drawn-up-from-machine-readable-sources-only.md), [ADR-040](ADR-040-an-application-on-d-bus-is-described-by-the-files-it-publishes-and-served-by-the-bridge.md), [ADR-054](ADR-054-the-bridge-runs-an-order-that-names-a-tool-from-its-accepted-sheet-recognised-with-hassil.md), [ADR-055](ADR-055-an-order-without-a-name-reaches-the-tools-that-play-as-the-bridge-watches-them-on-the-session-bus.md) and [ADR-056](ADR-056-a-tool-runs-once-and-a-launch-opens-its-targets-in-the-running-instance.md) put the standards of those tools, D-Bus, MPRIS, MCP, desktop entries and the completion formats of command lines, inside it. The target of #383 is a core that knows no implementation. Two ports already stand at its edge, the tool calls and the tool watch of [ADR-063](ADR-063-each-port-has-a-contract-package-and-adapters-are-packages-found-through-their-entry-points.md).

The maintainer decided on 2026-12-07 that MCP leaves the core: the core holds a neutral catalogue of the commands, with their parameters and their authorizations, an adapter on the agent's side presents it in MCP, an adapter on the tools' side runs its commands, and neither imports the other. On 2026-12-11 he chose one port per role rather than one adapter per standard.

## Decision

- **One port per role, one adapter per way of filling it.** Describing a tool, serving its commands to the assistant, launching it and watching what it plays are four roles, each a port with its contract package `aican-<port>` and one package per adapter, `aican-<port>-<adapter>`, of the shape of [ADR-066](ADR-066-an-adapter-package-has-one-shape-checked-on-every-package.md). The tool calls and the tool watch keep their ports. A standard that fills several roles, as D-Bus does, has an adapter in each.
- **The catalogue belongs to the core, in no standard's format.** A command has a name, a title, a description, its parameters as a JSON Schema, its hints and the action that runs it. The sheet kept on the disk is that catalogue, in the core's own document.
- **A source describes and declares.** `aican-tool-description` lists the commands of a tool from what it publishes. The keys of a `[[tools]]` table that say how a source reaches the tool belong to that source, which validates and documents them, as it does its own section of `[command_sheets]`: the core knows of a tool its alias, its program, the words its sources present it with and what they say of reaching it. The stored choice of an accepted tool holds the same declaration as before, so nothing is asked again.
- **The tool server port presents the catalogue to the assistant.** `aican-tool-server` hands an adapter one tool's catalogue, its name, its instructions and its commands, and a function that calls a command by its name. `aican-tool-server-mcp` presents it over MCP on stdio. Each call goes through the core, which refuses a command that was not accepted, checks its arguments and hands it to what runs it, so no adapter decides what may run.
- **The action of a command is the adapters' own.** A sheet keeps it as the source wrote it, and the core hands it, with the arguments, to the adapter that says it runs it, without reading it: no domain of the core knows what a method, a destination or a property is.
- **A standard is declared by the adapter that calls its tools.** `aican-tool-call` names, in values of its own, the orders a standard runs: the intent that asks for each, the command that runs it, whether it can be undone, whether the bridge runs it by itself by default, the level it takes and whom it reaches without a name. `aican-tool-call-dbus` declares those of MPRIS, and the core applies any standard the same way.
- **What runs and plays is told in the core's words.** A tool watch adapter is handed the accepted commands of each tool and says which tools it watches; it tells when a tool appears and leaves and when it plays. The core ranks the tools and aims the orders.
- **The core hands the assistant the servers of the accepted tools as commands to start**, a name, a program and its arguments, which it does not interpret.

## Consequences

- Another protocol between the assistant and the tools is a package more, and no change of the core.
- The adapters of the agent's side and of the tools' side cannot meet: the import contract of each package forbids every member its role does not allow.
- The core declares and imports none of dbus-fast, the MCP SDK and httpx, and no module of it names MPRIS.
- A key of `[[tools]]` or a table of `[command_sheets]` is refused when the package of its source is not installed.
- A sheet drawn up before this decision is an MCP listing, which the core no longer reads: the start says which tools are concerned, and `aican tools refresh` draws their sheets up again, without asking anything when the commands are those accepted.

## Alternatives considered

- **One adapter per standard, offering every role it can**: set aside by the maintainer. A D-Bus adapter would describe, call, launch and watch at once, so a tool described by one standard and launched by another would need two adapters that know each other.
- **The two sources of completion in one package**: one package per adapter is the rule, and what they share is little enough for a shared package.
- **The sheets kept as MCP listings, behind the tool server port**: a file of the core would stay in the format of one of its adapters, and replacing the adapter would leave the sheets unreadable.
- **Reading both formats of a sheet**: the core would keep knowing the format of MCP for files that one command draws up again.
