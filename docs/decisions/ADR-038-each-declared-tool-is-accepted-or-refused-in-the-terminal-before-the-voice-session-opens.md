# ADR-038 — Each declared tool is accepted or refused in the terminal, never by voice

**Date**: 2026-11-29, amended 2026-12-10, 2026-12-11 and 2026-12-20
**Status**: accepted; amended on 2026-12-20: the commands are those of the documentation, and a tool known by its D-Bus name reaches the assistant through the bridge's service

## Context

#125 wants the assistant to use the user's own tools by voice without being told they exist, and without ever answering that it is not allowed to: a permission prompt cannot be answered without a screen. It decides that authorizing is a step of its own, behind a port, run in the terminal before the voice session opens and never by voice; that one validation per tool authorizes it for the assistant and leads to its command sheet; that a choice is kept in a state file next to the sheets; that an accepted tool is asked about again only when a new version brings new commands or changes the parameters of one, found by comparing sheets with no language model; and that a tool removed from the list loses its files and its access.

[ADR-036](ADR-036-command-sheets-are-drawn-up-from-machine-readable-sources-only.md) draws up a sheet by running the tool's description protocol, and `aican tools refresh` ran it on every declared tool. A sheet drawn up before the user's consent would run a program the user may refuse.

The bridge has since become a service with no terminal of its own (#392), so nobody can be asked when a session opens: the maintainer decided on 2026-12-07 that a command run by hand on the machine accepts or refuses a tool, one by one, and that the bridge says by voice that a tool waits.

## Decision

- **A new ability, `authorize_tools`, in the `control` feature.** Its domain decides, as pure functions, the step of each declared tool from its choice and the fingerprint of its program: `ask` when it has no choice or was accepted as declared another way, `refused`, `recheck` when the program of an accepted tool changed, `keep` otherwise; which tools were forgotten; which commands of a new sheet need asking, those whose name and parameters are not among the ones accepted; and which tools are reachable, the accepted ones as they were declared. `Tool` moves to the feature's `domain`, shared by both abilities.
- **Ports.** `Consent` asks a question and answers accepted, refused or nothing; `Sheets` draws up a draft sheet without writing it, kept only once consent is given, and removes one; `Ledger` loads and saves the choices; `Programs` gives a program's fingerprint. The shell sets out `settle` for the start, `reconsider` for one tool, and `recheck` for drawing up again the sheet of an accepted tool.
- **Nothing is run before consent.** A tool never chosen is asked about with its declaration alone; its sheet is drawn up only once it is accepted. A refused tool, or one left unanswered, is never run and keeps no sheet.
- **A new version is found without running it.** The fingerprint is the SHA-256 of the program the `command` and the `mcp` command name, after their links, read and never run. When it changed, the accepted tool's sheet is drawn up again under the acceptance already given, compared with the commands the state file attests, and kept with no question when nothing is new or changed; otherwise the new or changed commands are asked about, and a refusal refuses the tool. A command that disappears asks nothing.
- **A choice that no longer holds is withdrawn.** An acceptance holds for the declaration accepted: a tool declared another way is asked about again and is out of reach until then. Left unanswered at start, a tool stays out of reach; reconsidered and left unanswered, it keeps its previous choice. A refusal is kept by alias.
- **First adapter: questions in the terminal.** `TerminalConsent` writes each question on the standard error and reads the answer from the standard input; the end of the input leaves the tool unanswered.
- **The state file.** `authorizations.state.json` in `command_sheets.directory`, a name no alias can take since aliases hold no dot, written atomically. For each tool: the decision, the declaration, the fingerprint and the commands accepted with their parameters, as plain JSON. It attests the commands accepted, so a sheet drawn up again never replaces what was consented to.
- **The commands.** Verbs of `aican tools` settle every declared tool in a terminal, one question each, at any time, whether the bridge runs or not; decide named tools again without asking, whatever was chosen, which is how a refusal is undone or an acceptance withdrawn; show the state of each; and draw up again the sheets of accepted tools only, through `recheck`, never running a tool that is not accepted. [Configuration](../configuration.md#authorize-your-tools) gives them.
- **A tool that waits is told by voice.** Each time it greets, at its start and at each new call, the bridge names the tools neither accepted nor refused, in the words of the language pack. It tells, and asks nothing: the answer is given in the terminal.
- **The session is handed the reachable tools, never the user's own settings.** The core reads the reachable tools from the state file each time it launches an agent, so a tool accepted during a call is reached from the next one, and hands the assistant's adapter their MCP servers and commands; each server becomes `tool-<alias>`, letters and digits between dashes, so that no alias takes the name of the bridge's own `voice` server or of a server of the agent's own settings. Two aliases that give the same server name stop the start with both names.

## Consequences

- A voice session reaches the accepted tools with no prompt, and nothing is written to the agent's own settings.
- Recheck runs the new version of an accepted tool before asking: its description protocol, under the rules of ADR-036, on the strength of the earlier acceptance. Asking first would mean asking with nothing to compare.
- A fingerprint sees a new version only when the program's own file changes. A console script whose package was upgraded, a server started through `uvx`, `npx` or an interpreter keeps its fingerprint: `aican tools refresh` draws up its sheet again on request. An application known only by its D-Bus name, with no file that describes or launches it, has no fingerprint.
- An MCP server is accepted whole: a new version exposes its new tools to the assistant at once, until a recheck asks about them.
- A tool with only a `command` is allowed to the agent's shell, but nothing tells the assistant it exists; a tool with only a `dbus` name reaches the assistant only through a service of the bridge that serves its accepted commands (#129).
- The questions are in English, as the commands' output is; the voice packs are not used in the terminal.

## Alternatives considered

- **Writing the allow rules to the agent's own settings.** They would apply to every session of the user, outside the bridge, and editing the user's settings is not the bridge's to do.
- **Asking by voice.** #125 forbids it: a consent heard and transcribed in the street is not reliable.
- **Running every accepted tool at every start to compare its sheet.** It would run programs at each launch for nothing; #125 has the start compare only the state file with the list, and a fingerprint costs one read.
- **Keeping the accepted commands only in the sheet.** `aican tools refresh` could overwrite it with new commands that were never accepted.
- **The alias itself as the server name.** An alias `voice` would replace the bridge's own server, and spaces or accents would leave the agent to rename the server, out of step with the titles the bridge allows.
