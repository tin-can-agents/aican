# ADR-033 — The voice server is ready when its health answers, and a lost voice is said

**Date**: 2026-11-18, amended 2026-12-10 and 2026-12-20
**Status**: accepted; amended on 2026-12-20: the script ships in the resources of the speech adapter's package, the wait for the health stops as soon as vLLM's process ends, and the bridge runs as a unit of its own, never bound to Voxtral's

## Context

On 2026-11-18, a voice session started while Voxtral was down. The bridge was up within seconds, heard the speaker and forwarded their words, but Voxtral needed about 114 s to load. From 19:26:28 to 19:27:27, every sentence the agent replied with failed with a refused connection, then was dropped: the speaker heard nothing, and the agent, whose `reply` tool had answered `sent`, believed it had been heard.

Three things allowed it:

- **The unit said nothing about readiness.** `scripts/voxtral.sh` creates its unit with `systemd-run`, `Type=simple` by default, so the unit was active as soon as `uv` started, long before vLLM could speak, and its default start timeout was shorter than the load. vLLM does not send `sd_notify`; its `/health` answers 200 only after « Application startup complete ».
- **Only the greeting waited.** The greeting polls `/health` before saying hello, but the agent's replies went straight to the synthesis, and a failed synthesis only logs the sentence and moves on to the next one ([ADR-024](ADR-024-the-bridge-plays-the-voice-as-the-speech-server-streams-it.md)).
- **The `reply` tool answers before the voice.** It hands the text to the conversation and answers `sent`; the synthesis happens later, so the tool cannot report a failure it has not seen yet.

## Decision

The voice server says when it is ready, and the bridge no longer drops a reply without saying so.

- **The unit is active only when Voxtral answers.** The script, `voxtral.sh`, ships in the `resources/` of the module of the speech adapter, `aican-speech-openai`. `systemd-run` gets `Type=exec`, an `ExecStartPost=` that asks the health route with `curl` until it answers 200, and only while vLLM's main process, `$MAINPID`, still lives, so that a process that ends fails the start at once, and a `TimeoutStartSec=` set by the script's `ready_within`, which bounds a process that lives and never answers. systemd 255 accepts `ExecStartPost` as a `--property` of a transient service, with the command line as its value; this was checked on throwaway units with a server that started late (the unit became active when its health answered), one that never started (the start job failed at the timeout), and a second `start` while the first one was activating (`systemctl --user start` waits for the same job). Starting the unit therefore returns once Voxtral is ready. Polling `/health` is the standard available here: vLLM implements no readiness notification of systemd's, and its documented health route is what Kubernetes probes use for the same purpose.
- **A voice lost during a session is said**, by a warning recorded at startup with the announcements; the rule is a scenario of turn taking.
- **The agent learns that its reply was not said.** The `reply` tool asks whether the voice is ready before handing a reply to the conversation, and returns an error when it is not. The tools whose effect does not need the voice are not checked.

## Consequences

- A Voxtral that never becomes ready fails its unit, instead of a unit active while nothing can speak.
- The warning sentence is one more line in each language's pack, voiced and cached with the announcements.
- Known limit: the sentences already handed to the conversation when Voxtral goes down are lost, the warning and the logs say so but do not bring them back; and between the health check and the synthesis, a reply can still fail. A follow-up could keep the sentences of a failed synthesis and say them when the health answers again, which needs a readiness state shared by the conversation and the hearing, and a decision on what to do with the words heard meanwhile.

## Alternatives considered

- **Socket activation.** systemd would hold the port and start Voxtral on the first connection, but vLLM cannot take a listening socket from systemd, and the first request would still wait for the whole load.
- **`ExecStartPre=` in the bridge's unit.** The bridge, a unit of its own, `aican.service`, would not start until Voxtral loaded, and the speaker would hear nothing meanwhile.
- **`Requires=`, `BindsTo=` or `PartOf=` between the bridge and Voxtral.** Tying the bridge's lifetime to Voxtral's would end the voice session whenever Voxtral restarts.
- **A `sent` answer kept for a reply the voice cannot say.** It is the behaviour that let the agent believe it had been heard.

## Risks

- **`/health` answering too early.** If a vLLM version answered 200 before it can synthesize, the unit would be active too soon and the first sentences would fail again; the warning would then say so and the `reply` tool would not catch it. Today `/health` answers only after « Application startup complete ».
- **The start timeout.** A start that takes longer than `ready_within` fails the unit; the model is downloaded beforehand, so a start reads it from the cache.
