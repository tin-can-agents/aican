# ADR-016 — The bridge keeps and speaks the board of agents

**Date**: 2026-11-13, amended 2026-12-08, 2026-12-10, 2026-12-11 and 2026-12-20
**Status**: accepted; amended on 2026-12-20: the board keeps each agent once, with its latest action, and names an action by its kind where its title could hold a command, an address or a query

## Context

Out on a run, the speaker hands work to the agent, which hands it to background agents and stays available to talk ([#3](https://github.com/tin-can-agents/aican/issues/3)). What a dashboard of agents gives on a screen has to be given by voice: what runs, what finished, and what came of it. The agent cannot be the only source: it forgets what it handed out once its context is summarized, and relying on it to report every start and end is the kind of rule it failed to follow before ([ADR-014](ADR-014-the-assistant-tells-when-it-works.md)).

The speaker does not want to hear what each agent does, only that work goes on and how much.

On 2026-12-08, #390 lets the bridge launch its agent over the Agent Client Protocol (ACP) v1. There, an agent that knows the client understands subagents announces each one as a child session, with its title, its work state, its own tool calls and its own messages; `claude-agent-acp` 0.115.1 does so for Claude Code's subagents, background ones included.

The agent also runs shell commands in the background, which the voice instructions and the refusal of long commands in the foreground push it to. `claude-agent-acp` marks such a call completed as soon as the command is handed off, so the bridge saw no work while the agent waited for it, and the hold music stopped. A client that declares `terminal_output` in the `_meta` of its capabilities gets the terminal of the command kept open after its result, and a `tool_call_update` carrying `terminal_exit` when the command ends; Claude Code then starts a turn on its own to read the result, which ends with a usage update carrying its cost.

## Decision

- The board's source is the assistant's adapter, through the port's tool calls. Over ACP, it is the agent's child sessions: a child announced at work starts an agent, titled with its title, else its description; its latest tool call is its latest action; its last message is the text it said since that action; an idle state ends it, even after the end of the prompt turn that started it. A Bash or PowerShell call of the main agent asked to run in the background, completed without `terminal_exit`, starts an agent too, named with the generic label of a shell command, never by its text or its description; its `terminal_exit` ends it at the first usage update with a cost that follows, the end of the turn that reads its result, and the close of the session ends every one still at work. The agent's other tool calls are not agents.
- The board is a pure domain in the conversation feature: the agents at work, each with its id, type, start time and latest action, the latest by the moment the bridge heard it, and a bounded number of the latest finished, each with its end time and last message. An agent appears on it once at most: a start of an agent found among the finished moves it back to work. Which starts, stops and actions change it is tested in `tests/features/conversation/domain/test_board.py`.
- The text of a command, an address or a query never reaches the board, the voice or the log: a tool call is the agent's own title only for the kinds whose title names a file, a task or a tool, and any other is named by a label of the language pack.
- Each change of the agents at work becomes an `AgentsChanged` event of turn taking. Turn taking keeps the latest one in a single slot and answers it with an `Announce` command once the conversation is quiet; when that is, and what becomes of the hold music, are scenarios of `tests/features/conversation/domain/turn_taking.feature`.
- The shell plays a clip voiced at startup: each language's TOML pack has an `announcements` table, voiced when Voxtral is ready and cached on disk under `speech_synthesis.cache_directory`, as the acknowledgements are. Only counts are said, and that none is left.
- The end of the last work is said too, once, by the bridge and never by the agent, whose instructions forbid it (#315): `Announce` with none at work, the `none_at_work` sentence of the pack. Turn taking says it when the assistant next ends a turn and has sent nothing to be said since the last work ended; a work that starts again, or an answer, drops it, and a work that ends while the assistant speaks asks for none. The end of that turn comes from the reminder of the assistant's adapter: the turn Claude Code opens by itself to read a result is not told to the bridge, but one that says nothing is reminded in a turn that is.
- The bridge's own MCP server gives the agent a `board` tool, with no input and a description in each language, that returns the board as JSON with the time now. The bridge allows it without asking, since it only reads.

## Consequences

- The speaker hears the agents start and finish, without the agent saying it and without its voice or their own being cut, and the agent can answer « what is running? » at any time from the board.
- The announcement goes into the loudspeaker's queue after the agent's last sentence or the acknowledgement; turn taking does not know its length.
- Changes that come while someone speaks are said as one count, the latest.
- The board starts empty with the bridge: an agent started before it is never counted, and its end changes nothing.
- The board lives in memory: it is lost when the bridge stops. The agent's subagents stop with it, and a reloaded session's history announces none of its past agents.
- The word « agent » is said aloud by the bridge only: the default instructions keep asking the agent never to speak of agents or delegation, so the counts are the one place the speaker hears of them, as Marc asked.
- An agent that announces no child session and leaves no command in the background leaves the board empty.
- A command in the background holds the hold music until the agent has read its result, not only until it ends, but its end depends on `terminal_exit`, an extension of `claude-agent-acp` outside the ACP schema: an agent that never sends it keeps the command at work until its session closes.
- The end of the last work is said only after the agent's reminder is answered, some seconds after the music stopped; an agent whose reports are not known as such, or a turn ended by a stop before any other, leaves the silence.

## Alternatives considered

- **Say that no work is left as soon as the count falls to zero, or after a delay**: the agent's answer, which takes seconds or minutes to come, would follow a sentence that says nothing is left.
- **End a command in the background at its `terminal_exit`**: the count falls to zero before the turn that reads its result starts, and the music stops for the gap between them.
- **Follow the commands through the asynchronous tasks of `claude-agent-acp`**: that lifecycle is sent only to a client of its AIR extension, a larger protocol of its own, where `terminal_output` asks for a single flag.
- **Let the agent announce the agents**: it depends on the agent following an instruction, which [ADR-014](ADR-014-the-assistant-tells-when-it-works.md) set aside for the hold music, and forgets after a summary.
- **Synthesize each announcement when it is due**: no startup cost, but it waits for Voxtral, about a second, competes with the agent's sentences, and turn taking would have to tell the bridge's sentences from the agent's to know what an interruption cut.
- **Announce what each agent does**: the speaker asked not to hear it; what each does stays on the board, as its latest action, for the agent to read when asked.
- **Queue every change**: a burst of agents starting would be read out one by one, where a dashboard shows only the current count.
