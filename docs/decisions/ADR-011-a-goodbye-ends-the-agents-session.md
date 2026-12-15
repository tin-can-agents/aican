# ADR-011 — A goodbye ends the agent's session

**Date**: 2026-11-11, amended 2026-12-10, 2026-12-11 and 2026-12-15
**Status**: accepted

## Context

Ending a voice session meant leaving Mumla and closing the terminal by hand, which the speaker cannot do without a screen (#6). Saying it is over, in any words, should end the conversation and the agent, after a goodbye the speaker hears.

The maintainer decided on 2026-12-07 (#392) that the bridge, which becomes a service, stays up after a goodbye and waits: only the agent is quit, and a new call launches a new one, for a new conversation.

On 2026-12-11, a noise transcribed as « Bye. » was routed as a goodbye and forwarded; the agent said goodbye, and the bridge closed its session in the middle of work, then dropped everything heard until the speaker left the call and came back. The maintainer decided that the bridge never ends a session on its own initiative, whatever the work in progress: only the speaker's spoken yes ends it.

The bridge reaches its agent over the Agent Client Protocol v1 and launches it itself, as a child process. ACP v1 ends a session with `session/close`: nothing needs a signal sent to a process the bridge did not start.

## Decision

- The bridge exposes a tool, `end_session`, next to `reply`, in its own MCP server, `voice`, served over ACP, or over HTTP to an agent without MCP-over-ACP. Its `text` is the goodbye. The agent calls it when the speaker says the session is over; the instructions say a mere stop ends the work, not the session, and that the bridge asks the speaker to confirm.
- The goodbye joins the replies in order. Once it has played, turn taking has the bridge ask, in a sentence of the language pack, whether to end the session, then wait a bounded time, the setting `confirm_end_within`, for the answer. Only a yes ends it: the transcription of the speaker's words, one or several of a list of the language pack kept apart from the words of approval, so that a mere « hm » confirms nothing. Turn taking then orders the bridge to leave. Anything else keeps the session going as if no goodbye had been said: other words, a no among them, reach the agent as the speaker's next turn, and a silence that lasts, a new reply of the agent or a cut by a program drop the question. The shell logs the question, the yes and why the session goes on. What a noise, words over the goodbye or the question and a yes said too early do are scenarios of `tests/features/conversation/domain/turn_taking.feature`.
- The same confirmation stands whatever brought the goodbye, the router's `end` route, which only chooses the acknowledgement and forwards the words, or the agent's own judgement: both reach the bridge only through `end_session`.
- Leaving sends `session/close`, then stops the agent's process, which the bridge launched: its standard input is closed, and it is terminated, then killed, if it does not end on its own. No signal is sent to anything the bridge did not start.
- A confirmed goodbye also puts the bridge to sleep at once (#414), even while the speaker is still in the call, so that the engines give the graphics card and the memory back as soon as the session ends: the maintainer decided so on 2026-12-14, after a session ended by a yes had kept Whisper and Voxtral loaded for as long as he stayed in the channel. The next call wakes it, the arrival of someone it listens to, which the transport tells, or `aican session start`; it then launches a new agent and greets. An end the person asks for otherwise, by `aican session stop` or by leaving the call, quits only the agent: the bridge keeps its place on the transport and its engines loaded, until it goes to sleep, and waits for a new call. An arrival before the goodbye is not a new call. Until then, turn taking takes nothing it hears and keeps nothing of the conversation that ended, as its scenarios tell.
- The session that a goodbye closed is forgotten: the adapter removes the id it saved, so that the next agent starts a new session, without the notice that the previous one could not be picked up. A bridge stopped without a goodbye still reloads its session.
- While agents are at work, the goodbye is not said: the bridge asks aloud whether to stop everything, and the agent, told so, calls `end_session` again when the speaker agrees. That second goodbye is then said and confirmed as any other.
- The tools the user accepted are read again for each new agent.
- An agent that stops by itself, without a goodbye, still ends the bridge, which reloads the session at its next start.
- An agent that could not start, its session never open, does not end the bridge, decided on 2026-12-15 (#826): the bridge says so, in a sentence of the language pack, keeps its engines loaded and waits for a new call, as after `aican session stop`, which launches it again.
- The bridge allows `end_session` without asking, as it does every tool of its own server, since the speaker has no screen to answer a permission prompt; after a stop, it allows only `reply`.

## Consequences

- Ending a session takes one more exchange, the question and its yes; a noise heard as a goodbye costs a question, never the session.
- A yes the transcription invents within the wait still ends the session; the wait is short and the list holds no murmur, to keep that rare.
- A whole conversation ends by voice and gives the graphics card back at once; the next call waits for the engines and the speech server to load again.
- After `aican session stop`, the speech server keeps the GPU between two calls, until the bridge goes to sleep.
- A transport that tells no arrival, such as the machine's microphone and speakers, brings no new call by itself: `aican session start` wakes the bridge.
- Someone who stays in the call after the goodbye leaves it and comes back, or runs `aican session start`, to call again.
- While a stop is in force, `end_session` is refused like every tool of the bridge's own server but `reply`.

## Alternatives considered

- **Ending the bridge with the agent**, as first decided: a new call would wait for the speech server to load, about two minutes, and something else would have to see the call come.
- **Speech after a goodbye as a new call.** The end of a sentence said over the goodbye would launch an agent at once, and the bridge would listen all the time, which #414 refuses.
- **Trusting the agent to ask when in doubt**, as first decided: the agent cannot hear how confident the transcription was, and a noise heard as « Bye. » leaves it no doubt.
- **Taking the words of approval as the yes**: they include « hm » and « mm », which noise and hesitations produce, and a session closed by mistake costs the work in progress.
- **A confirmation for the router's `end` route only**: the agent's goodbye after a noise forwarded would still end the session.
- **A keyword recognised by the bridge itself**, such as the end route of the acknowledgements: ruled out in #6. A phrase said in passing would cut the session too abruptly, and the agent could not ask for confirmation.
- **Asking the speaker to close the terminal**: what #6 sets out to avoid.
