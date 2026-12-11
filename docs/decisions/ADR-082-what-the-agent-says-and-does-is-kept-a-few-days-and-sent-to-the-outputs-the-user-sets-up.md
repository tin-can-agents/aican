# ADR-082 — What the agent says and does is kept a few days, and sent to the outputs the user sets up

**Date**: 2026-12-11
**Status**: accepted

## Context

Since the agent is launched by the bridge and reached over ACP ([ADR-029](ADR-029-the-assistant-is-reached-through-a-port-shaped-like-acp.md)), a voice session has no terminal. What the agent writes and does is heard only as far as it says it aloud: when something goes wrong, nothing shows it, and a conversation cannot be read again in writing (#394). The maintainer decided on 2026-12-07 and 2026-12-08 that this output is kept on the machine for seven days, one JSON Lines file per conversation, readable by the user only and cleared with `aican history clear`; that it can be redirected to a file or to any stream, whatever displays it; that it leaves the machine only through an output the user has set up; and that a client that connects late gets the current conversation, and may ask for those of the last days.

Three forces meet. The output is private: it holds what the user asked, the commands the agent ran, the files it read. [ADR-023](ADR-023-the-board-tells-each-agents-latest-action.md) keeps the text of commands, searches and addresses off the board and out of the log for that reason. The voice comes first: a disk that fails or a program that reads slowly must not be heard. And [ADR-063](ADR-063-each-port-has-a-contract-package-and-adapters-are-packages-found-through-their-entry-points.md) puts each interchangeable part behind a port whose core names no adapter.

## Decision

- **The form is ACP's own.** Each message is a `session/update` notification of ACP, as the agent sent it, one JSON object per line: ACP's framing on stdio is the format of the files and of the streams alike, so that any reader of ACP reads them. The assistant's adapter sees the messages as they cross its connection, in their order, and gives the bridge each update of the agent and, as ACP does when it replays a session, each prompt it sends as `user_message_chunk` updates. No other message is given, so neither the agent's environment, nor the token of the bridge's own server ([ADR-072](ADR-072-an-agent-without-mcp-over-acp-reaches-the-bridges-tools-over-a-loopback-http-server-with-a-token-per-session.md)), nor what a session loaded again replays. The bridge adds one thing, the moment, in the `_meta` that ACP leaves to extensions, as `aican/at`.
- **A conversation is a session of the agent.** A bridge started again that reloads its session goes on in the same file; the updates of a subagent are in the conversation of the agent that launched it.
- **The history is the core's, the outputs are adapters.** The history is always kept, in the XDG state directory, and needs no output. The `agent_output` port, in the contract package `aican-agent-output`, gives each output a feed and nothing else: what comes from now on, the current conversation from its start and then what comes, an earlier conversation, or the list of those kept. `file` appends to a file, `socket` streams over a Unix socket. None is set up by default, so nothing leaves the history unless the user names an output.
- **One writer, then the followers.** One task writes each message to the history, then hands it to each output's own queue without waiting. A follower that joins reads the history and enters the list under the same lock, so it misses nothing and gets nothing twice. An output too far behind is let go, with a warning, and comes back to the whole current conversation by connecting again. An output that fails is told on the bus and in the log; the voice, the history and the other outputs go on.
- **A Unix socket, not a port.** The socket is in the user's runtime directory, for the user's account alone, and nothing is opened to the network. A program that connects is sent the current conversation with nothing to ask, so that `socat` is a client. It may ask for an earlier one with ACP's `session/load`, and for the list with `_aican/sessions`, the underscore ACP asks of an extension: ACP's own `session/list` must give the folder of each session, which the history does not know. Any other request is refused: the socket only reads, it does not prompt the agent.
- **Remote devices wait for the pairing of calls.** A phone will read the output once paired as for calls ([ADR-078](ADR-078-livekit-carries-the-call-encrypted-end-to-end-and-nothing-in-clear.md)), with the same keys and envelopes (#123). Until then there is none, and no other way in is built.

**Privacy.**

- **The history holds what the log and the board leave out, on purpose.** The board is read aloud by the agent and the log is what a person attaches to a report: both stay without the text of commands, searches and addresses. The history is the one place that keeps them, since knowing what the agent ran is what it is for. It is therefore closed to the other accounts, files and folder alike, bounded in days, outside the directory of the logs, and never repeated: no message of it goes to the log, the telemetry or Sentry, and a history that cannot be written is told without what it held.
- **Seven days is counted per message.** A session may be reloaded for weeks, so a conversation that goes on loses its oldest messages, and one that ended is deleted once its last message is too old. The bridge purges when it starts and as it runs; a bridge that is stopped purges nothing until it starts again.
- **Clearing is immediate, even while the bridge runs.** `aican history clear`, the bridge's writes and its purges hold one lock on the directory, so that no rewriting puts back what was cleared. A conversation under way starts a new file with its next message.

## Consequences

- The history holds whatever the agent read or ran, secrets included: the output of a command and the content of a file are in ACP's updates. It is on the disk in clear, as the agent's own transcripts are, for which the bridge is not responsible and which `aican history clear` leaves as they are.
- What a user's `file` output holds is the user's: the bridge neither purges nor clears it. The lines still waiting for it when the bridge stops are lost to it, and are in the history.
- Connecting reads the whole current conversation in memory, as long as it is sent.
- The words the agent says aloud are the arguments of its calls to `reply`, as ACP tells them.
- A program connected to the socket that leaves while nothing is said is noticed at the next message only.

## Alternatives considered

- **A format of the bridge's own**, each line a sentence, a speaker and a time: easier to read with `cat`, but a second vocabulary to maintain beside ACP's, which would lose what it did not foresee.
- **The bridge as a whole ACP agent on the socket**, to be opened by any ACP client: the client would expect to open sessions and to prompt, which the bridge would refuse; the messages stay the same if one day it does.
- **The history as one more output**, an adapter in a package: a late client of the socket needs the history, and an adapter may not reach another; and turning it off would leave its files unpurged.
- **The rotation of `aican-rotation`** ([ADR-021](ADR-021-files-rotated-daily-and-kept-for-a-bounded-number-of-days.md)): it turns one file a day and counts the days the bridge ran, when the history has a file per conversation and is kept a number of calendar days.
- **`systemd-tmpfiles`**, the standard purge of old files by age: it works on whole files, so a conversation that goes on would never lose anything, and the user would have to install its configuration.
- **A TCP port or a websocket on the loopback**: any account of the machine, and any page open in a browser, could reach it, so it would need a token; the permissions of a Unix socket do that work.
- **A journal of systemd**: it is shared by every service of the user, has one retention for all of them, and cannot be cleared of one conversation.
