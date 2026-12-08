# ADR-029 — The assistant is reached through a port shaped like ACP

**Date**: 2026-11-16, amended 2026-12-08
**Status**: accepted

## Context

[ADR-027](ADR-027-every-brick-of-the-voice-chain-is-swappable-behind-a-port.md) puts the assistant second in its order of work: a neutral port of our own, whose notions and messages follow the [Agent Client Protocol](https://agentclientprotocol.com/protocol/overview) (ACP), with Claude Code as its first adapter (#79). Until then, the conversation called a port named `Claude`, shaped like Claude Code's channel notification, and left by a callable that sent `SIGTERM` to Claude Code's process. The board of agents read the models of Claude Code's activity hook and its `subagent` task type, the stop rule in *understanding* parsed the `PreToolUse` event and wrote its denial, and the tool hook's entry point listed Claude Code's tool names.

ACP's specification, checked on 2026-11-16, has a client prompt an agent with `session/prompt`, which is answered with a stop reason (`end_turn`, `max_tokens`, `max_turn_requests`, `refusal`, `cancelled`); interrupt it with `session/cancel`; end a session with `session/close`. While the turn runs, the agent sends `session/update` notifications: `agent_message_chunk`, `tool_call` with an id, a title, a kind and a status, `tool_call_update` with the fields that changed, `plan`, among others. ACP has no notion of a subagent, of an agent ending the session, or of an update outside a prompt turn.

On 2026-12-07, #250 adopted ACP v1 as the way the bridge reaches its agent, the bridge launching it over stdio as v1 requires, with the launch command coming from the configuration or the adapter and never from the core. #389, decided on 2026-12-08, sets the first ACP adapter. In ACP v1, a client answers `session/request_permission`, whose tool call carries an id, a title, a kind, its raw input and options to allow or reject, once or always; nothing standard names the tool itself, which only an agent's own `_meta` may carry. `claude-agent-acp`, checked at 0.115.1, titles a tool of an MCP server `mcp__<server>__<tool>` and a shell command with the command's text, of kind `execute`, and queues a prompt sent while a turn runs.

## Decision

The conversation reaches the assistant through the `Assistant` port in `hold_conversation/domain/ports.py`, whose messages live in `hold_conversation/domain/assistant.py`. An adapter is a package that fills the same messages in the contract `aican-assistant`, which the entry point translates into the domain's:

- **`prompt(Prompt)`**, after `session/prompt`: the words heard, whether they cut the assistant off, and the acknowledgement the speaker hears. The interruption is told with the next prompt rather than as a `session/cancel`, because the speaker cuts the assistant's voice, not its work.
- **`close()`**, after `session/close`, once a goodbye has been said.
- **Session updates** streamed back to the bridge:
  - `AgentMessageChunk`, after `agent_message_chunk`: a reply, with a clip to play, or `closing` when the assistant asks to end the session, which ACP lacks.
  - `TurnStarted` and `TurnEnded`, for a prompt turn and its end. `TurnEnded` says whether work is left in the background and lists the agents still running, when the assistant knows them; it carries no stop reason, since nothing in the bridge acts on one yet.
  - `ToolCall`, `ToolCallUpdate` and `ToolCallCompleted`, after `tool_call` and `tool_call_update`: an agent at work is a tool call, titled with its type, updated with its latest action, and completed with its last message.

The **Claude Code adapter**, `aican-assistant-claude-code`, with the commands of Claude Code's hooks and settings, keeps everything Claude Code's: the MCP channel and its experimental `claude/channel` capability, turning a prompt into a channel notification and the channel's tools into message chunks; the activity hook, whose wire format between hook and bridge is unchanged and whose events become session updates as the bridge hears them, keeping the rule that only a `subagent` task is an agent; the tool hook's answer, with Claude Code's tool names and its `PreToolUse` denial, asking *understanding* only whether a tool is refused after a stop; and the process, ended with `SIGTERM` on close. The adapter listens to the hooks beside the conversation, so neither the channel's entry point nor the voice wiring knows the activity socket.

Turn taking's events are named after the assistant, `AssistantBusy` and `AssistantIdle`, and its scenarios speak of the assistant.

### The ACP adapter (#389)

The **ACP adapter**, `aican-assistant-acp`, registered as `acp`, reaches an agent over ACP v1 with the official ACP SDK for Python:

- **The bridge launches the agent.** Its command, arguments, environment and working directory are the adapter's settings, `[assistant.acp]`; the core names no agent. The adapter sends `initialize` with protocol version 1 and refuses an agent that answers another, then `session/new`; it publishes `Ready` once the session is open, and `Failed` when the agent cannot be launched, speaks another protocol, or ends on its own.
- **Prompts.** `prompt` and `tell` each send a `session/prompt` without waiting for its answer, carrying the interruption, the acknowledgement and a failed order in the request's `_meta`. A turn is told from the first prompt sent to the last answer received, since the agent may queue a prompt behind another. The `agent_message_chunk` of a turn are gathered into one message, said at a tool call or at the end of the turn, so that the bridge does not speak word by word; a chunk outside a turn is said at once. `tool_call` and `tool_call_update` become the port's tool calls; an update that completes or fails one completes it. `close` sends `session/close`, then stops the agent's process. A stop sends `session/cancel`, and refuses every permission until the next message.
- **The contract hands the adapter what holds for any agent.** `Bridge` carries the accepted tools as a neutral list, the MCP servers by name with their command and arguments and the commands, which the core reads from the state file where each tool accepted at the terminal is kept, without knowing the tools themselves; the bridge serves the commands of an application on D-Bus with its own `aican-serve-tool`. `Words` carries the sentence that tells a refusal, from the core's language packs.
- **Permissions are answered from the accepted tools, by the standard fields only.** The adapter declares each accepted MCP server in `session/new`, in the stdio form, as `tool-<alias>` in letters and digits between dashes, the name the Claude Code adapter gives them too; two aliases that give one name stop the launch. A request is granted when its title is a tool of one of these servers, its prefix built from the setting `tool_title` and followed by a tool name, for a kind other than `execute`; or when its kind is `execute` and its raw input's `command` is an accepted command, alone or with arguments, holding no shell operator. Everything else is rejected, and the refusal is said, so that the speaker can widen the list at the terminal; after a stop, a request is rejected in silence. Nothing is approved by voice.
- **Conformance.** `aican-testing` adds `AssistantSessionConformance`, a suite run through the port on scripted sessions: a reply within its turn, a tool call told and completed, a command and a server tool granted or refused, a command joined to another by the shell refused, a stop, a session closed, and an assistant that dies. An adapter runs it by giving a fixture that turns each scenario into a section of its own. A fake ACP agent in `aican-testing`, launched by the adapter like any agent and written over JSON-RPC with the standard library alone, plays these scripts, so the ACP adapter passes the suite with no real agent and no network.

The Claude Code adapter still covers what ACP does not yet replace in the bridge: the voice instructions and the bridge's own tools, carried by its MCP channel; the board of agents, fed by its hooks; resuming the conversation after a restart; and the way a voice session starts today, with `claude-voice.sh`.

## Consequences

- Another assistant plugs in as one more package, registered in `aican.assistants`, with no change to turn taking, the board or the voice wiring.
- The **ACP adapter** maps almost one to one, and inverts the processes, the bridge spawning the agent. It still lacks what ACP does not give: ending the session from the agent, speaking only what the agent means to be said, and telling its subagents, which #390 and #391 take up. Until #391, every message of the agent is said, and every tool call is on the board as an agent.
- The SDK is under Apache 2.0, an exception to the licence allow-list accepted by the maintainer on 2026-12-08; its package declares no licence, so pip-licenses sees it as unknown.
- The title of a tool is the agent's own text: an agent that titles its tools another way is followed by changing `tool_title`, and one whose titles carry no tool name gets every server tool refused.
- `TurnEnded` and the tool calls carry the list of running agents because Claude Code tells it at each stop; an assistant that does not leaves it out, and the board keeps what it knows.
- The voice instructions, the tool descriptions in the language files, the `claude` settings section and the `claude` span of the traces still name Claude Code. The settings move by port in their own unit, as ADR-027 orders; the span name stays, so as not to break what reads the traces.
- The README's sequence diagrams and guide still speak of Claude, the only assistant a person talks to today.

## Alternatives considered

- **Reading the tool's name in the agent's `_meta`**, such as `claude-agent-acp`'s `_meta.claudeCode`. It names the tool exactly, but ties the ACP adapter to one agent.
- **Letting the agent allow the accepted tools itself**, through its own settings, and refusing every request that reaches the client. A request for an accepted tool would never be granted by the bridge, and each agent would need settings of its own.
- **The adapter reading the state file of the accepted tools itself.** It would copy the core's format into an adapter; the core already reads it for `aican-assistant-launch`.
- **The refusal's sentence in the adapter's own resources.** The sentence holds for any agent, and the adapter does not know the language; the language packs already hold the bridge's sentences.
- **Saying each `agent_message_chunk` as it comes.** The agent streams its text in fragments, which would be said one by one.
- **Waiting for a prompt's answer in `prompt`.** The conversation would stop listening while the agent works.

- **ACP's own messages as the port**, JSON-RPC included. ADR-027 already set it aside: it ties the core to a protocol that is not stable and that Claude Code does not speak.
- **An interruption as `cancel()`**. The speaker who cuts the voice does not ask the assistant to drop its work, and Claude Code's channel has no cancel: it would have been a method no adapter honours.
- **A stop reason on `TurnEnded`**. Claude Code's hooks do not tell an error from a stop once they reach the bridge, and nothing reads it; it can be added with the first adapter that has one.
- **Subagents as a notion of their own.** ACP has none, and tool calls already carry an id, a title, updates and an end, which is all the board needs.
- **Sending the neutral updates over the activity socket.** It would change the wire between hook and bridge, so a hook and a bridge from two checkouts could not talk during an upgrade, for no gain: the conversion is the adapter's own business.
