# ADR-040 — An application on D-Bus is described by the files it publishes and served by the bridge

**Date**: 2026-11-30, amended 2026-12-10 and 2026-12-20
**Status**: accepted; amended on 2026-12-20: a tool may be launched by a program it declares instead of its desktop entry, a launch starts nothing when the tool already runs and answers once the tool can be driven, and an action is read only by the adapter that runs it

## Context

#129 wants the assistant to drive the applications that publish their actions on D-Bus, VLC through MPRIS first, without knowing D-Bus, and with the consent and security of an MCP server accepted under [ADR-038](ADR-038-each-declared-tool-is-accepted-or-refused-in-the-terminal-before-the-voice-session-opens.md). [ADR-036](ADR-036-command-sheets-are-drawn-up-from-machine-readable-sources-only.md) drew up a D-Bus sheet by introspecting the running application: an application that is not running gets no sheet, the sheet changes with the version and the state of what runs, and a sheet drawn up later would mean starting the application to find out what it offers.

The interfaces of such an application are often published as files: the MPRIS specification keeps the introspection XML of `org.mpris.MediaPlayer2` and `org.mpris.MediaPlayer2.Player` in its repository, with a `tp:docstring` for each member. Checked on 2026-11-30 at commit `84d2ccffdf`: dbus-fast's `Node.parse` reads both files, 41 commands come out of them, and their node names, `/Media_Player` and `/Player_Interface`, are not the object path, which the specification gives only in its text, `/org/mpris/MediaPlayer2`. The `DesktopEntry` property of MPRIS names the desktop entry, but it can only be read from a running application.

`gio launch <file.desktop> <arguments>`, checked on GLib 2.84: it refuses an unknown leading-dash argument as an option of its own, turns `--` into a stray file argument, passes every argument through `g_file_new_for_commandline_arg`, and returns at once once the application is started.

## Decision

- **Declared description links.** A `[[tools]]` entry may list the introspection files that describe the application, https links or local paths, with the object they describe. When the links are given, the bridge never introspects the application for that tool; live introspection stays only for a D-Bus tool with no description. A link is read at most 1 MiB, and a redirection that leaves https is refused.
- **A desktop entry, named explicitly.** A tool names its desktop entry by its id, looked up in the `applications` folder of the XDG data directories. A small pure parser reads only the keys needed of its `[Desktop Entry]` group, with the escapes, the quoting and the field codes of the Desktop Entry specification, and gives one `launch` command whose targets follow the entry's field codes; an entry the specification says not to show or launch gives none.
- **Nothing is started to discover anything, and the sheet never changes while the bridge runs.** The links and the entry are read at each start, when the tools are checked, and their digests join the fingerprint of ADR-038: a change is compared as a new version of a program is, new or changed commands are asked about again in the terminal, removed ones are not. A link that cannot be read keeps the accepted sheet, says so, and never withdraws the tool. No digest is declared next to a link: pinning a commit in the link is how a description is frozen.
- **A service per accepted tool.** `aican-serve-tool --alias <alias>`, a new entry point, serves through a tool server adapter, over MCP on stdio by default (#379), the commands of the tool's stored sheet whose name and parameters the state file attests, and only the actions an adapter it holds runs: `dbus-method`, `dbus-property`, `desktop-launch` and `program-launch`; a tool refused, never chosen, declared another way or without a sheet exposes nothing. The core hands the assistant, for each accepted tool with a `dbus` name and no `mcp` server, this service as `tool-<alias>`, so the permissions granted to accepted servers cover it unchanged.
- **D-Bus calls through a static proxy.** A call goes through dbus-fast's `MessageBus.get_proxy_object`, with an introspection `Node` built from the action the sheet keeps, its signature and what it returns, never from introspecting the application, and with `NO_AUTO_START`, so that no call starts an application through D-Bus activation. Each JSON value is checked against its D-Bus type before anything is sent, since a message the bus refuses, such as an invalid object path, makes the daemon drop the connection; a variant takes a boolean, a number or a text.
- **The launch through gio, checked first.** `launch` runs `gio launch <entry> <targets>`, without a shell, its standard output kept off the MCP stream and in a session of its own, after a pure domain check that each target is an absolute path or an absolute URI with its scheme, which no target starting with a dash can be; anything else is refused before gio runs, and `--` is never passed. Since 2026-12-11 (#379) the launch is an adapter of the tool launch port, `aican-tool-launch-gio`, and the check of the targets belongs to the contract of that port, so every adapter holds it.
- **A declared program instead of the desktop entry.** A tool may declare the program and arguments that launch it, in place of its desktop entry, never both; its `launch` runs that program through the tool launch adapter `aican-tool-launch-setsid`, its targets checked by the same rule and put after the declared arguments.
- **One instance per tool.** Before either launch, the service asks the bus whether the tool's declared name has an owner. Without one, the tool is launched, and `launch` answers once the name is taken, so that `done` means the tool can be driven; with one, nothing is started, and the targets are opened in the running instance through a standard command of the tool's accepted sheet only.
- **One more kind of action.** `desktop-launch`, with the entry's path and what it takes, joins ADR-036's actions. Its source writes it and only the adapter that launches it reads it, so a document of another kind, or whose fields lack their types, is no action and never runs.

## Consequences

- VLC gets a sheet with no VLC running and no network access but GitLab's at start, the same on every machine for the same commit of the specification, each command described in the words of the specification.
- An application whose interfaces publish no file keeps live introspection, and its sheet still needs it running.
- The service runs only what the user accepted, as it was declared: a description that changes adds nothing to what the assistant may call until it is accepted again in the terminal.
- Reading the docstrings parses the XML with ElementTree, which Ruff's S314 flags; the one ignore that allows it follows the engine of `aican-tool-description-dbus`, which reads them; the file is linked by the user, at most 1 MiB, and expat refuses entity expansion attacks since 2.4.1, as dbus-fast's own parsing of the same text already relied on.
- `gio` from GLib becomes a runtime requirement of the launch; without it, `launch` answers why.
- The fingerprint of a described tool needs its links read at every start; an unreachable link costs the timeout of `command_sheets.dbus.timeout` before the start goes on.

## Alternatives considered

- **Live introspection at start.** It needs the application running, and the sheet would follow its version and state.
- **Launching the application at start to introspect it.** #129 forbids starting anything to find out what it offers, and it would start a player, and its sound, at every launch of the bridge.
- **A hard-coded MPRIS specification.** It would hold one standard inside the bridge, out of step with the published one; a link to the published files works for any standard.
- **[mcdbus](https://pypi.org/project/mcdbus/).** MIT, one author, it discovers the bus at runtime and lets calls through on the session bus without confirmation, the full access #129 rules out.
- **subpop/mcp_dbus and rmcp-mpris.** The first exposes the bus generically to an MCP client, the second MPRIS only, in Rust; neither reads declared descriptions nor fits the consent of ADR-038.
- **PyGObject and Gio for the calls and the launch.** It binds GLib and wants its main loop beside anyio; dbus-fast is already the D-Bus client of ADR-036, and `gio launch` gives the launch of a desktop entry without the binding.
- **pyxdg for the desktop entry.** No release since 2022; the few keys needed are read by a parser of ours, property-tested against the specification's quoting.
- **A `Bash(vlc *)` rule.** It would give VLC any argument, Lua scripts and `--sout` writes to any file included.
- **FastMCP's OpenAPI support.** Out of scope here; taken since for web services (#311).
