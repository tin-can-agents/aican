# ADR-023 — The board tells each agent's latest action

**Date**: 2026-11-15, amended 2026-12-10 and 2026-12-11
**Status**: accepted, extends [ADR-016](ADR-016-the-bridge-keeps-and-speaks-the-board-of-agents.md) and [ADR-020](ADR-020-the-board-of-agents-reopens-a-resumed-agent.md)

## Context

The board of agents ([ADR-016](ADR-016-the-bridge-keeps-and-speaks-the-board-of-agents.md)) tells which agents work, since when and on what task, but not what each one is doing now. Asked how a task goes, the agent can only say that it runs, when the person wants to hear « it has been waiting for the CI for two minutes ».

An agent reached over ACP announces each subagent as a child session and sends the child's own tool calls on it, each with a title the agent writes and no time of the call.

## Decision

- **A tool call of a subagent becomes an action.** The assistant's adapter tells the port a `ToolCallUpdate` with the agent's id, the title of the call and the moment the bridge heard it. A tool call of the main agent is no action.
- **The board keeps the latest action of each agent**, ordered by that moment, and the `board` tool returns it.
- **The text of a command, an address or a query never reaches the board, the voice or the log.** The history of the conversations, which is neither said nor logged, is where it can be read. The action is the agent's own title only for the ACP kinds whose title names a file, a task or a tool: `read`, `edit`, `delete`, `move`, `think`, `switch_mode` and `other`, the kind a tool call that gives none takes. A shell call, kind `execute`, is named by a label of the language pack, as is a search, kind `search`, whose title `claude-agent-acp` writes as the grep command line it equals, and a call of kind `fetch`, which `claude-agent-acp` gives both a page fetched, titled with its address, and a web search, titled with its query; any other kind, and a new title that gives no kind, is named as a shell call. The same text stays out of the log line of a refused foreground command.

## Consequences

- The agent can answer « what is it doing? » with the latest action and how long ago it happened.
- The action is the call about to run: a command that runs for minutes, such as watching the CI, stays the latest action until the agent's next call, which is what the person wants to hear.
- A password, a token or a path written in a command, a search pattern, the address of a page or the words of a web search stays out of the board, the log and the voice; the agent can only say that a subagent runs a command, searches the files or browses the web, not which.
- The path of a file read or edited, and the name of a tool, `server: tool` for an MCP tool, still reach the board; a path that carries a secret would leak there.
- An agent that changes a title without giving its kind has the call named as a shell call, even when it is not one.

## Alternatives considered

- **The end of a call instead of its start**: a long command, the case that matters, would show the previous action for its whole run.
- **Keep the command and hide only what looks like a secret**: no pattern finds every password or token, and one missed leaks; naming the kind leaks nothing.
- **Remember the kind of each call to name a title that gives none**: `claude-agent-acp` gives the kind with every title, so the state would serve only other agents, which naming such a title as a shell call keeps safe.
- **Read each agent's transcript to find its latest action**: the transcripts are an agent's internal format, and reading them on every board read would cost more than one message per call.
